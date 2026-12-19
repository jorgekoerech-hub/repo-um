"""Leitura local de metadados bibliográficos de EPUB e PDF."""
import re
import zipfile
from urllib.parse import unquote
from xml.etree import ElementTree as ET

MAX_XML = 2 * 1024 * 1024
DC = "{http://purl.org/dc/elements/1.1/}"
OPF = "{http://www.idpf.org/2007/opf}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
IGNORAR = {"unknown", "untitled", "anonymous", "sem título", "desconhecido", "none", "n/a"}


class ErroLeitura(ValueError):
    """Erro que pode ser exibido ao leitor sem revelar detalhes do documento."""


def limpar(valor):
    if not isinstance(valor, str):
        return ""
    texto = " ".join(valor.replace("\0", "").split())
    return "" if texto.casefold() in IGNORAR else texto


def ano(valor):
    m = re.match(r"(?:D:)?([1-9]\d{3})", limpar(valor))
    return m[1] if m else ""


def isbn(valor):
    texto = limpar(valor)
    if texto.lower().startswith(("urn:uuid:", "doi:", "http:", "https:")):
        return ""
    m = re.search(r"(?<!\d)(?:97[89][ -]?)?(?:\d[ -]?){9}[\dXx](?!\d)", texto)
    return m[0].upper() if m else ""


class SemDTD(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ErroLeitura("Não é possível ler metadados XML com declarações DTD.")


def xml(dados):
    if len(dados) > MAX_XML:
        raise ErroLeitura("Os metadados do arquivo são grandes demais.")
    return ET.fromstring(dados, parser=ET.XMLParser(target=SemDTD()))


def texto(no):
    return limpar("".join(no.itertext()))


def autores(nomes):
    return ", ".join(dict.fromkeys(n for n in nomes if n))


def ler_epub(arquivo):
    with zipfile.ZipFile(arquivo) as pacote:
        def documento(nome):
            item = pacote.getinfo(nome)
            if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ErroLeitura("O EPUB usa um tipo de compactação incompatível.")
            if item.file_size > MAX_XML:
                raise ErroLeitura("Os metadados do EPUB são grandes demais.")
            with pacote.open(item) as entrada:
                return xml(entrada.read(MAX_XML + 1))

        if "META-INF/container.xml" not in pacote.namelist():
            raise ErroLeitura("O arquivo compactado não é um EPUB válido.")
        container = documento("META-INF/container.xml")
        caminho = container.find(".//{*}rootfile")
        if caminho is None or not caminho.get("full-path"):
            raise ErroLeitura("O EPUB não indica onde ficam os metadados.")
        nome = caminho.get("full-path")
        raiz = documento(nome if nome in pacote.namelist() else unquote(nome))
        meta = raiz.find("{*}metadata")
        if meta is None:
            return {}
        # EPUB 2 registra funções em atributos. O EPUB 3 pode usar refines.
        detalhes = {(e.get("refines"), e.get("property")): texto(e)
                    for e in meta.findall("{*}meta") if e.get("refines")}

        def detalhe(no, campo):
            return detalhes.get(("#" + no.get("id", ""), campo), "")

        titulos = meta.findall(DC + "title")
        principal = next((texto(n) for n in titulos if detalhe(n, "title-type") == "main"), "")
        nomes = []
        for pessoa in meta.findall(DC + "creator"):
            funcao = pessoa.get(OPF + "role") or detalhe(pessoa, "role")
            if not funcao or funcao.lower() in ("aut", "author"):
                nomes.append(texto(pessoa))
        datas = meta.findall(DC + "date")
        publicacao = next((ano(texto(n)) for n in datas if n.get(OPF + "event") == "publication"), "")
        data = next((ano(texto(n)) for n in datas if not n.get(OPF + "event")), "")
        ids = [texto(n) for n in meta.findall(DC + "identifier")]
        ids.sort(key=lambda v: "isbn" not in v.lower())
        return {
            "titulo": principal or next((texto(n) for n in titulos if texto(n)), ""),
            "autor": autores(nomes),
            "editora": limpar(meta.findtext(DC + "publisher")),
            "ano": publicacao or data,
            "isbn": next((isbn(v) for v in ids if isbn(v)), ""),
        }


def ler_xmp(dados):
    raiz = xml(dados)

    def valores(tag):
        for no in raiz.iter(DC + tag):
            itens = list(no.iter(RDF + "li"))
            for item in itens or [no]:
                yield texto(item)

    return {
        "titulo": next(valores("title"), ""),
        "autor": autores(valores("creator")),
        "editora": next(valores("publisher"), ""),
        "ano": ano(next(valores("date"), "")),
        "isbn": next((isbn(v) for v in valores("identifier") if isbn(v)), ""),
    }


def completar_pelo_texto(campos, conteudo):
    # Só considera rótulos explícitos, sem adivinhar o título ou a data pela posição.
    rotulos = {
        "titulo": r"t[ií]tulo", "autor": r"autor(?:a|ia|es)?", "editora": r"editora",
        "cidade": r"(?:cidade|local de publica[cç][aã]o)", "edicao": r"edi[cç][aã]o",
        "ano": r"ano(?: de publica[cç][aã]o| da edi[cç][aã]o)?",
    }
    for campo, rotulo in rotulos.items():
        if not campos.get(campo):
            m = re.search(r"^[ \t]*" + rotulo + r"[ \t]*:[ \t]*(.+)$", conteudo, re.I | re.M)
            if m:
                campos[campo] = ano(m[1]) if campo == "ano" else limpar(m[1])
    if not campos.get("isbn"):
        m = re.search(r"\bISBN(?:-1[03])?[\s:–-]*([0-9][0-9Xx -]{8,30})", conteudo, re.I)
        if m:
            campos["isbn"] = isbn(m[1])


def ler_pdf(arquivo):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ErroLeitura("Para verificar PDFs, instale o pypdf conforme o README e reinicie o aplicativo.") from None

    leitor = PdfReader(arquivo, strict=False)
    if leitor.is_encrypted and not leitor.decrypt(""):
        raise ErroLeitura("O PDF está protegido por senha.")
    info = leitor.metadata or {}
    campos = {
        "titulo": limpar(info.get("/Title")), "autor": limpar(info.get("/Author")),
        "editora": limpar(info.get("/Publisher")), "edicao": limpar(info.get("/Edition")),
        "cidade": limpar(info.get("/City")), "isbn": isbn(info.get("/ISBN")),
        # A criação do PDF pode ser posterior à publicação da obra.
        "ano": ano(info.get("/PublicationDate") or info.get("/Year")),
    }
    try:
        fluxo = leitor.trailer["/Root"].get("/Metadata")
        if fluxo:
            xmp = ler_xmp(fluxo.get_object().get_data())
            campos.update({k: v for k, v in xmp.items() if v})
    except Exception:
        # Um bloco XMP danificado não invalida o dicionário Info.
        pass
    if not all(campos.values()):
        for pagina in range(4):
            try:
                folha = leitor.pages[pagina]
            except Exception:
                break
            try:
                completar_pelo_texto(campos, folha.extract_text()[:20000])
            except Exception:
                continue
    return campos


def ler_livro(arquivo):
    assinatura = arquivo.read(1024)
    arquivo.seek(0)
    if b"%PDF-" in assinatura:
        formato, ler = "PDF", ler_pdf
    elif assinatura.startswith(b"PK\x03\x04"):
        formato, ler = "EPUB", ler_epub
    else:
        raise ErroLeitura("O arquivo não foi reconhecido. Por enquanto, use PDF ou EPUB.")
    try:
        campos = ler(arquivo)
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura(f"Não foi possível ler o {formato}. O arquivo pode estar corrompido ou protegido.") from None
    return {"formato": formato, "campos": {k: v for k, v in campos.items() if v}}
