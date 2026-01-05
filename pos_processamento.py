import re

def normalizar_texto(texto: str) -> str:
    texto = texto.strip()
    texto = texto.replace("\n", " ")
    texto = " ".join(texto.split())  # remove espaços duplicados
    return texto

def remover_frases_curta(texto: str, min_chars=10) -> str | None:
    if len(texto) < min_chars:
        return None
    return texto

def filtrar_idioma_basico(texto: str) -> bool:
    # aceita apenas letras latinas, números e pontuação comum
    padrao = r'^[A-Za-zÀ-ÿ0-9 ,.!?\'"-]+$'
    return bool(re.match(padrao, texto))

def repeticao_excessiva(texto: str) -> bool:
    palavras = texto.lower().split()
    return len(set(palavras)) / max(len(palavras), 1) < 0.5

def limpar_transcricao(texto: str) -> str | None:
    texto = normalizar_texto(texto)

    if not remover_frases_curta(texto):
        return None

    if not filtrar_idioma_basico(texto):
        return None

    if repeticao_excessiva(texto):
        return None

    return texto
