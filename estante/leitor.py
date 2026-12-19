"""Leitor local. Cada livro aberto usa uma cópia temporária e um identificador aleatório."""
import base64
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path
from zipfile import ZipFile

from metadados import ErroLeitura


def abrir_documento(arquivo):
    try:
        import pymupdf as pdf
    except ImportError:
        raise ErroLeitura("Instale os pacotes de requirements.txt e reinicie o aplicativo.") from None
    assinatura = arquivo.read(1024)
    arquivo.seek(0)
    if b"%PDF-" in assinatura:
        tipo = "PDF"
    elif assinatura.startswith(b"PK\x03\x04"):
        with ZipFile(arquivo) as pacote:
            if "META-INF/container.xml" not in pacote.namelist():
                raise ErroLeitura("O arquivo não é um EPUB válido.")
            if sum(i.file_size for i in pacote.infolist()) > 256 * 1024 * 1024:
                raise ErroLeitura("O EPUB é grande demais para abrir no leitor.")
        tipo = "EPUB"
        arquivo.seek(0)
    else:
        raise ErroLeitura("O leitor aceita livros em PDF ou EPUB.")
    doc = pdf.open(stream=arquivo.read(), filetype=tipo.lower())
    if doc.needs_pass:
        doc.close()
        raise ErroLeitura("O arquivo exige senha. Abra o original no seu aplicativo de leitura.")
    if tipo == "EPUB":
        doc.layout(width=465, height=660, fontsize=15)
    if not doc.page_count:
        doc.close()
        raise ErroLeitura("Não encontrei páginas para ler.")
    return doc, tipo


def imagem(pagina, lado, capa=False):
    import pymupdf as pdf
    escala = lado / max(pagina.rect.width, pagina.rect.height)
    pix = pagina.get_pixmap(matrix=pdf.Matrix(escala, escala), alpha=False, annots=False)
    if capa and pix.is_unicolor:
        return None
    dados = pix.tobytes("jpeg", jpg_quality=87)
    return "data:image/jpeg;base64," + base64.b64encode(dados).decode("ascii")


def primeira_pagina(arquivo):
    arquivo.seek(0)
    doc, _ = abrir_documento(arquivo)
    with doc:
        return imagem(doc[0], 640, capa=True)


def processar_pagina(pedido):
    # Esta função roda apenas no processo filho. Caminhos são gerados pelo servidor.
    from consulta import baixar
    caminho = Path(pedido["caminho"])
    if pedido.get("link"):
        with caminho.open("w+b") as arquivo:
            baixar(pedido["link"], arquivo)
    try:
        with caminho.open("rb") as arquivo:
            doc, formato = abrir_documento(arquivo)
        with doc:
            numero = min(pedido["pagina"], doc.page_count)
            pagina = doc[numero - 1]
            try:
                texto = pagina.get_text("text", sort=True).strip()
            except Exception:
                texto = ""
            return {"formato": formato, "pagina": numero, "total": doc.page_count,
                    "imagem": imagem(pagina, 1750), "texto": texto}
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura("Não foi possível abrir esta página. Confira se o livro está íntegro e sem proteção.") from None


def trechos(texto, limite=1600):
    """Divide sem descartar texto e prioriza uma pausa natural entre pedidos de áudio."""
    texto = re.sub(r"(?<=\w)-\n(?=[a-zá-ú])", "", texto)
    texto = " ".join(texto.split())
    partes = []
    while len(texto) > limite:
        corte = max(texto.rfind(sep, 0, limite) for sep in (". ", "! ", "? ")) + 1
        if corte < limite // 2:
            corte = texto.rfind(" ", 0, limite)
        if corte < 1:
            corte = limite
        partes.append(texto[:corte])
        texto = texto[corte:].lstrip()
    if texto:
        partes.append(texto)
    return partes


class Sessoes:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ex-libris-")
        self.dados = {}
        self.lock = threading.RLock()

    def encerrar(self):
        self.temp.cleanup()

    def fechar(self, token):
        with self.lock:
            sessao = self.dados.pop(token, None)
            if sessao:
                Path(sessao["caminho"]).unlink(missing_ok=True)

    def abrir(self, link, entrada=None, pagina=1):
        token = secrets.token_hex(20)
        with self.lock:
            for chave, s in list(self.dados.items()):
                if time.monotonic() - s["uso"] > 3600:
                    self.fechar(chave)
            if len(self.dados) >= 6:
                raise ErroLeitura("Feche um livro aberto antes de continuar.")
            caminho = Path(self.temp.name) / token
            self.dados[token] = {"uso": time.monotonic(), "caminho": str(caminho)}
        try:
            if entrada is not None:
                caminho.write_bytes(entrada)
            return self.pagina(token, pagina, link)
        except Exception:
            self.fechar(token)
            raise

    def pagina(self, token, numero, link=None):
        from consulta import executar_isolado
        with self.lock:
            sessao = self.dados.get(token)
            if not sessao:
                raise ErroLeitura("A sessão de leitura terminou. Reabra o livro.")
            sessao["uso"] = time.monotonic()
            caminho = sessao["caminho"]
        resultado = executar_isolado({"caminho": caminho, "link": link, "pagina": numero})
        partes = trechos(resultado["texto"])
        with self.lock:
            sessao.update(pagina=resultado["pagina"], partes=partes)
        return dict(resultado, sessao=token, partes=len(partes))

    def trecho(self, dados):
        with self.lock:
            sessao = self.dados.get(dados.get("sessao")) if isinstance(dados.get("sessao"), str) else None
            indice = dados.get("parte", 0)
            if not sessao or sessao.get("pagina") != dados.get("pagina"):
                raise ErroLeitura("Reabra a página antes de iniciar a narração.")
            partes = sessao.get("partes", [])
            if type(indice) is not int or not 0 <= indice < len(partes):
                raise ErroLeitura("Não há texto para narrar nesta página.")
            sessao["uso"] = time.monotonic()
            return partes[indice]
