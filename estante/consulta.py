"""Consulta pública sob demanda. Nenhum cookie ou endereço de arquivo é registrado."""
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import sys
from contextlib import closing
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from pathlib import Path
from tempfile import SpooledTemporaryFile
from threading import BoundedSemaphore
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit

from metadados import ErroLeitura, ler_livro

TAMANHO_MAX = 64 * 1024 * 1024
CONSULTAS = BoundedSemaphore(2)
ACESSO = "O arquivo exige permissão. Use um link que permita baixar o livro sem login."


def link_valido(link):
    if not isinstance(link, str) or re.search(r"[\s\x00-\x1f\x7f\\]", link):
        return False
    try:
        url = urlsplit(link)
        return (url.scheme in ("http", "https") and bool(url.hostname)
                and url.username is None and url.port != 0)
    except ValueError:
        return False


def download_drive(link):
    """Converte o compartilhamento em download sem mudar o endereço salvo na ficha."""
    url = urlsplit(link)
    if url.hostname not in ("drive.google.com", "docs.google.com"):
        return link
    query = parse_qs(url.query)
    match = re.fullmatch(r"/file/(?:u/\d+/)?d/([\w-]+)(?:/.*)?", url.path)
    if match:
        ident = match[1]
    elif url.path in ("/open", "/uc"):
        ident = query.get("id", [""])[0]
    else:
        return link
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", ident):
        raise ErroLeitura("O link do Google Drive não identifica um arquivo.")
    params = {"id": ident, "export": "download"}
    if "resourcekey" in query:
        params["resourcekey"] = query["resourcekey"][0]
    return "https://drive.usercontent.google.com/download?" + urlencode(params)


def enderecos_publicos(host, porta):
    ips = []
    for _, _, _, _, destino in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(destino[0])
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or ip.is_loopback or ip.is_link_local or ip.is_unspecified):
            raise ErroLeitura("A verificação aceita apenas endereços públicos da internet.")
        ips.append(str(ip))
    if not ips:
        raise ErroLeitura("Não foi possível localizar o servidor do arquivo.")
    return ips


def conexao(url):
    host = url.hostname.encode("idna").decode("ascii")
    porta = url.port or (443 if url.scheme == "https" else 80)
    ips = enderecos_publicos(host, porta)

    def conectar(destino, timeout, source_address):
        # Conecta só aos IPs validados, sem resolver o domínio pela segunda vez.
        for ip in ips:
            try:
                return socket.create_connection((ip, porta), timeout, source_address)
            except OSError:
                if ip == ips[-1]:
                    raise

    cls = HTTPSConnection if url.scheme == "https" else HTTPConnection
    conn = cls(host, porta, timeout=10)
    # O nome original continua no cabeçalho Host e na verificação do certificado TLS.
    conn._create_connection = conectar
    return conn


def baixar(link, arquivo):
    atual = download_drive(link)
    for _ in range(6):
        if not link_valido(atual) or len(atual) > 16384:
            raise ErroLeitura("O servidor redirecionou para um endereço inválido.")
        url = urlsplit(atual)
        if url.hostname == "accounts.google.com":
            raise ErroLeitura(ACESSO)
        alvo = quote(url.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if url.query:
            alvo += "?" + quote(url.query, safe="/%?:@!$&'()*+,;=-._~")
        with closing(conexao(url)) as conn:
            conn.request("GET", alvo, headers={"User-Agent": "ExLibris/1.0",
                                             "Accept": "application/pdf, application/epub+zip, */*"})
            with conn.getresponse() as resposta:
                if resposta.status in (301, 302, 303, 307, 308):
                    local = resposta.getheader("Location")
                    if not local:
                        raise ErroLeitura("O redirecionamento do arquivo está incompleto.")
                    atual = urljoin(atual, local)
                    continue
                if resposta.status in (401, 403):
                    raise ErroLeitura(ACESSO)
                if resposta.status == 404:
                    raise ErroLeitura("Arquivo não encontrado. Confira se o link ainda é válido.")
                if resposta.status != 200:
                    raise ErroLeitura(f"O servidor não entregou o arquivo (HTTP {resposta.status}).")
                if resposta.length is not None and resposta.length > TAMANHO_MAX:
                    raise ErroLeitura("O arquivo ultrapassa o limite de 64 MB.")
                while True:
                    parte = resposta.read(65536)
                    if not parte:
                        break
                    if arquivo.tell() + len(parte) > TAMANHO_MAX:
                        raise ErroLeitura("O arquivo ultrapassa o limite de 64 MB.")
                    arquivo.write(parte)
                arquivo.seek(0)
                cabecalho = arquivo.read(512).lstrip().lower()
                arquivo.seek(0)
                if cabecalho.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
                    if url.hostname in ("drive.google.com", "drive.usercontent.google.com"):
                        raise ErroLeitura("O Drive pediu confirmação ou login. Verifique se o download direto está disponível.")
                    raise ErroLeitura("O link abriu uma página. Cole o link direto de um PDF ou EPUB.")
                return
    raise ErroLeitura("O endereço redirecionou muitas vezes. Use um link direto.")


def consultar(link):
    with SpooledTemporaryFile(max_size=4 * 1024 * 1024) as arquivo:
        baixar(link, arquivo)
        resultado = ler_livro(arquivo)
        try:
            from leitor import primeira_pagina
            capa = primeira_pagina(arquivo)
            if capa:
                resultado["capa"] = capa
        except Exception:
            # Uma miniatura indisponível não impede a importação dos dados.
            pass
        return resultado


def verificar_link(link):
    if not link_valido(link) or len(link) > 4096:
        raise ErroLeitura("Informe um link válido que comece com https:// ou http://.")
    return executar_isolado(link)


def executar_isolado(pedido):
    if not CONSULTAS.acquire(blocking=False):
        raise ErroLeitura("Há outras consultas em andamento. Tente novamente em instantes.")
    try:
        # Limita o tempo de toda a operação, inclusive DNS e interpretação do arquivo.
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            input=json.dumps(pedido).encode(), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=35, check=False,
        )
        if proc.returncode:
            raise ErroLeitura("Não foi possível processar o arquivo dentro dos limites de leitura.")
        dados = json.loads(proc.stdout)
        if "erro" in dados:
            raise ErroLeitura(dados["erro"])
        return dados
    except subprocess.TimeoutExpired:
        raise ErroLeitura("A leitura demorou mais de 35 segundos. Tente novamente.") from None
    finally:
        CONSULTAS.release()


def executar():
    if sys.platform.startswith("linux"):
        import resource
        _, maximo = resource.getrlimit(resource.RLIMIT_AS)
        limite = 512 * 1024 * 1024
        if maximo != resource.RLIM_INFINITY:
            limite = min(limite, maximo)
        resource.setrlimit(resource.RLIMIT_AS, (limite, maximo))
    try:
        pedido = json.load(sys.stdin.buffer)
        if isinstance(pedido, dict):
            from leitor import processar_pagina
            return processar_pagina(pedido)
        return consultar(pedido)
    except ErroLeitura as exc:
        return {"erro": str(exc)}
    except (TimeoutError, socket.timeout):
        return {"erro": "O servidor demorou a responder. Tente novamente."}
    except ssl.SSLError:
        return {"erro": "Não foi possível validar a conexão segura com o servidor."}
    except (OSError, HTTPException, ValueError):
        return {"erro": "Não foi possível baixar o arquivo. Confira o endereço e a conexão."}


if __name__ == "__main__":
    # Mensagens nativas do renderizador não podem se misturar à resposta JSON.
    import os
    with os.fdopen(os.dup(1), "wb") as saida:
        os.dup2(2, 1)
        saida.write(json.dumps(executar()).encode())
