"""Execute com python3 tests/oficina.py em um ambiente com Playwright e Chromium."""

from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright


HTML = Path(__file__).resolve().parents[1] / "oficina" / "index.html"
NUCLEO = "Em 7 de março de 2025, a Associação de Moradores (AM) apresentou recurso"
FIM = "questionar restrições a feiras e eventos durante o verão"
FRASE = f"{NUCLEO} para {FIM}."


def verificar(pagina):
    def clicar(nome):
        pagina.get_by_role("button", name=nome, exact=True).click()

    def versoes():
        pagina.click("#gerador button.primary")
        return pagina.locator("#resultado .sample").all_text_contents()

    pagina.fill("#frase", FRASE)
    for nome in ["Textual", "Temática", "Interpretativa", "Completa"]:
        clicar(nome)
        prompt = pagina.input_value("#prompt-leitura")
        assert prompt.count(FRASE) == 1
        assert prompt.count("Análise ") == (3 if nome == "Completa" else 1)
    assert pagina.locator("[data-etapa]").count() == 3
    assert pagina.locator(".criterios li").count() == 6
    assert "Com que objetivo a Associação" in pagina.inner_text("#resultado")
    assert "não comprova" in pagina.inner_text("#resultado")
    pagina.click(".prompts summary")
    clicar("Copiar prompt")
    assert pagina.locator(".prompts [role=status]").inner_text()
    clicar("Comparar as duas ordens →")
    assert pagina.input_value("#relacao") == "fim"
    assert pagina.input_value("#nucleo") == NUCLEO
    assert pagina.input_value("#apoio") == FIM
    assert versoes() == [
        FRASE,
        f"Para {FIM}, a Associação de Moradores (AM) apresentou recurso em 7 de março de 2025.",
    ]

    pagina.select_option("#relacao", "causa")
    pagina.fill("#nucleo", FRASE)
    pagina.fill("#apoio", "restrições a feiras e eventos durante o verão.")
    assert not versoes()
    assert "repetida" in pagina.inner_text("#resultado")
    clicar("Restaurar divisão do texto")
    assert versoes()[0] == FRASE
    clicar("Revisar")
    assert pagina.input_value("#reescrita").startswith("Para questionar")
    pagina.fill("#reescrita", "A associação não recorreu porque o prazo acabou.")
    clicar("Conferir reescrita")
    aviso = pagina.inner_text("#conferencia")
    assert all(x in aviso for x in ["data", "negação", "finalidade para causa", "AM"])

    clicar("Gerar")
    pagina.fill("#frase", FRASE.replace(" para ", "\npara ").replace(" feiras", "\nfeiras"))
    assert versoes()[0] == FRASE
    pagina.fill("#frase", "A associação recorreu.")
    pagina.select_option("#relacao", "causa")
    pagina.fill("#apoio", "restrições a feiras e eventos durante o verão")
    assert not versoes()
    assert "grupo nominal" in pagina.inner_text("#resultado")
    pagina.fill("#apoio", "as restrições a feiras prejudicaram os moradores")
    assert len(versoes()) == 2
    for texto in ["Ana viajou para Salvador.", "A rua fechou. A escola abriu."]:
        pagina.fill("#frase", texto)
        assert pagina.input_value("#relacao") == ""
        assert not versoes()
    pagina.fill("#frase", "O trem parou porque o trem parou.")
    assert not versoes()
    clicar("Revisar")
    assert "repete" in pagina.inner_text("#resultado")
    clicar("Analisar")
    assert NUCLEO not in pagina.input_value("#prompt-leitura")
    pagina.fill("#frase", "O aviso cita a regra. Portanto, a medida exige exame.")
    clicar("Completa")
    assert "Conclusão possível" in pagina.inner_text("#resultado")
    pagina.fill("#frase", "O aviso é <b>urgente</b>.")
    clicar("Interpretativa")
    assert not pagina.locator("#resultado b").count()
    assert "<b>urgente</b>" in pagina.input_value("#prompt-leitura")
    pagina.set_viewport_size({"width": 360, "height": 800})
    assert pagina.evaluate("document.body.scrollWidth <= innerWidth")
    pagina.fill("#frase", "")
    assert not pagina.locator("#prompt-leitura").count()


if __name__ == "__main__":
    with sync_playwright() as p:
        navegador = p.chromium.launch(executable_path=which("chromium"))
        pagina = navegador.new_page(locale="pt-BR", offline=True)
        pagina.set_default_timeout(4000)
        erros = []
        pagina.on("pageerror", lambda erro: erros.append(str(erro)))
        pagina.set_content(HTML.read_text(encoding="utf-8"))
        verificar(pagina)
        assert not erros, erros
        navegador.close()
        print("Leituras, prompts, revisão e geração conferidos offline.")
