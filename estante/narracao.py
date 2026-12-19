"""Configuração local e API de síntese de fala do OpenRouter."""
import json
import os
import re
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

ENDERECO = "/api/v1/audio/speech"
ERROS = {
    400: "O OpenRouter recusou os parâmetros. Confira o modelo de voz e a voz selecionada.",
    401: "O OpenRouter não aceitou a chave. Confira as configurações.",
    402: "Saldo insuficiente no OpenRouter para esta narração.",
    403: "Sua chave não tem permissão para esta operação no OpenRouter.",
    404: "Modelo ou serviço de voz indisponível. Atualize a lista nas configurações.",
    429: "O limite de solicitações foi atingido. Aguarde e tente novamente.",
}


def requisitar(chave, pedido=None):
    catalogo = pedido is None
    cabecalhos = {"Accept": "application/json" if catalogo else "audio/*",
                  "X-OpenRouter-Title": "Ex Libris"}
    if chave:
        cabecalhos["Authorization"] = "Bearer " + chave
    if not catalogo:
        cabecalhos["Content-Type"] = "application/json"
    try:
        # Destino fixo e sem redirecionamentos para proteger a chave.
        with closing(HTTPSConnection("openrouter.ai", timeout=12 if catalogo else 80)) as conn:
            if catalogo:
                conn.request("GET", ENDERECO + "/models", headers=cabecalhos)
            else:
                conn.request("POST", ENDERECO, json.dumps(pedido).encode(), cabecalhos)
            with conn.getresponse() as resposta:
                if resposta.status != 200:
                    raise ValueError(ERROS.get(resposta.status, "O OpenRouter não concluiu a solicitação. Tente novamente."))
                tipo = resposta.getheader("Content-Type", "").split(";")[0].lower()
                limite = 12 * 1024 * 1024
                dados = resposta.read(limite + 1)
                if not dados or len(dados) > limite:
                    raise ValueError("Resposta vazia ou grande demais do OpenRouter.")
                if not catalogo and tipo not in ("audio/mpeg", "audio/mp3", "application/octet-stream"):
                    raise ValueError("O modelo não entregou áudio MP3. Confira as configurações.")
                return dados
    except (OSError, HTTPException):
        raise ValueError("Não foi possível chegar ao OpenRouter. Confira a conexão e tente novamente.") from None


class Narracao:
    def __init__(self, banco):
        self.arquivo = Path(str(banco) + ".tts.json")
        self.lock = Lock()

    def _ler(self):
        try:
            config = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"chave": "", "modelo": "", "voz": ""}
        except (OSError, ValueError):
            raise ValueError("Não foi possível ler as configurações locais de voz.") from None
        if not isinstance(config, dict) or not all(isinstance(config.get(k), str) for k in ("chave", "modelo", "voz")):
            raise ValueError("Configurações de voz inválidas.")
        return config

    def publica(self):
        cfg = self._ler()
        return {"temChave": bool(cfg["chave"]), "modelo": cfg["modelo"], "voz": cfg["voz"]}

    def salvar(self, dados):
        with self.lock:
            cfg = self._ler()
            for campo in ("modelo", "voz", "chave"):
                valor = dados.get(campo, "")
                if not isinstance(valor, str) or len(valor) > (512 if campo == "chave" else 180):
                    raise ValueError("Confira o tamanho dos campos de voz.")
                valor = valor.strip()
                if campo != "chave" or valor:
                    cfg[campo] = valor
            if dados.get("remover") is True:
                cfg["chave"] = ""
            if cfg["chave"] and not re.fullmatch(r"[!-~]+", cfg["chave"]):
                raise ValueError("A chave não pode conter espaços ou quebras de linha.")
            if cfg["chave"] and not re.fullmatch(r"[\w.:-]+/[\w.:/-]+", cfg["modelo"]):
                raise ValueError("Selecione ou digite o identificador completo do modelo TTS no OpenRouter.")
            tmp = None
            try:
                with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.arquivo.parent,
                                        prefix=".ex-libris-", suffix=".tts.json", delete=False) as f:
                    tmp = Path(f.name)
                    json.dump(cfg, f)
                os.replace(tmp, self.arquivo)
            except OSError:
                raise ValueError("Não foi possível salvar as configurações de voz.") from None
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)
            return self.publica()

    def modelos(self):
        dados = requisitar("")
        try:
            modelos = []
            for item in json.loads(dados)["data"]:
                vozes = set()
                for saida in item.get("output_modalities", []):
                    if isinstance(saida, dict):
                        params = saida.get("supported_parameters") or {}
                        vozes.update((params.get("voice") or {}).get("values") or [])
                modelos.append({"id": item["id"], "vozes": sorted(vozes)})
            if modelos:
                return sorted(modelos, key=lambda m: m["id"])
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
        raise ValueError("O catálogo de voz não está disponível. Você pode digitar o identificador do modelo.")

    def sintetizar(self, texto):
        cfg = self._ler()
        if not cfg["chave"] or not cfg["modelo"]:
            raise ValueError("Cadastre a chave e o modelo do OpenRouter nas configurações.")
        pedido = {"model": cfg["modelo"], "input": texto, "response_format": "mp3"}
        if cfg["voz"]:
            pedido["voice"] = cfg["voz"]
        return requisitar(cfg["chave"], pedido)
