from pathlib import Path
from datetime import datetime
import time
import queue  # Controla filas, concorrência, comunicação entre theads, processmanto assíncrono, streaming de audio/video

from pydantic.v1 import Extra
from streamlit import container
from streamlit_webrtc import WebRtcMode, webrtc_streamer  # Captura audio e vídeo
import streamlit as st
# import pydub
from openai import OpenAI
# doeenv - bibliotaca utilizada para carregar as variáveis de ambiente do arquivo .env
from dotenv import find_dotenv, load_dotenv

from pos_processamento import limpar_transcricao

# Constante com o caminho completo da pasta 'arquivos', onde serão gravadas as transcrições das reuniões
PASTA_ARQUIVOS = Path(__file__).parent / 'arquivos'  # Caminho completo
PASTA_ARQUIVOS.mkdir(exist_ok=True)  # Se a pasta já existe, não faça nada

PROMPT = '''
Faça o reumo do texto delimitado por #### 
O texto é a transcrição de uma reunião.
O resumo deve contar com os principais assuntos abordados.
O resumo deve ter no máximo 300 caracteres.
O resumo deve estar em texto corrido.
No final, devem ser apresentados todos acordos e combinados 
feitos na reunião no formato de bullet points.

O formato final que eu desejo é:

Resumo reunião:
- escrever aqui o resumo.

Acordos da Reunião:
- acrodo 1
- acordo 2
- acordo 3
- acordo n

texto: ####{}####
'''

# Carrega as varáveis de ambiente
# Carrega as variáveis de ambiente (key da openai)
_ = load_dotenv(find_dotenv())
client = OpenAI()


def salvar_titulo(pasta_reuniao, titulo):
    salvar_arquivo(pasta_reuniao / 'titulo.txt', titulo)


def salvar_arquivo(caminho, conteudo):
    with open(caminho, 'w') as f:
        f.write(conteudo)


def ler_arquivo(caminho):
    if caminho.exists():
        with open(caminho) as f:
            return f.read()
    else:
        return ''


def gerar_resumo(pasta_reuniao):
    transcricao = ler_arquivo(pasta_reuniao / 'transcricao.txt')
    # Limitando o promp, para passar pro GPT
    MAX_PROMPT = 6000
    # Despresa o início da reunião, considerando o, que o mais impportante, 6000 caracteres
    transcricao = transcricao[-MAX_PROMPT:]
    resumo = chat_openai(mensagem=PROMPT.format(transcricao))
    salvar_arquivo(pasta_reuniao / 'resumo.txt', resumo)


def listar_reunioes() -> dict:
    # Lista contendo o caminho completo das pastas das reuniões
    lista_reunioes = PASTA_ARQUIVOS.glob('*')
    lista_reunioes = list(lista_reunioes)  # Converte para lista
    lista_reunioes.sort(reverse=True)
    reunioes_dict = {}
    for pasta_reuniao in lista_reunioes:
        # Nome da pasta, sem o caminho ou arquivo sem o sufixo (extenção)
        data_reuniao = pasta_reuniao.stem

        if len(data_reuniao.split('_')) != 6:
            continue  # Ignora pastas inválidas

        ano, mes, dia, hora, minuto, segundo = data_reuniao.split('_')
        data_formatada = f'{dia}/{mes}/{ano} {hora}:{minuto}:{segundo}'
        reunioes_dict[data_reuniao] = data_formatada
        titulo = ler_arquivo(pasta_reuniao / 'titulo.txt')
        if titulo != '':
            reunioes_dict[data_reuniao] += f' - {titulo}'

    return reunioes_dict

# ---------Chat e Transcrição-----------------


def chat_openai(
    mensagem,
    modelo='gpt-4o-mini',  # 'gpt-3.5-turbo-1106'
):
    try:
        mensagens = [{'role': 'user', 'content': mensagem}]
        resposta = client.chat.completions.create(
            model=modelo,
            messages=mensagens,
        )
        return resposta.choices[0].message.content
    except Exception as e:
        return 'Erro ao gerar resumo. Tente novamente mais tarde'


def transcreve_audio(caminho_audio: str) -> str:
    # Transcreve um arquivo de áudio para texto em português
    try:
        with open(caminho_audio, 'rb') as arquivo_audio:  # rb - lê o audio em bytes
            transcricao = client.audio.transcriptions.create(
                file=arquivo_audio,
                model='whisper-1',  # 'gpt-4o-mini-transcribe',
                language='pt'
            )
        return transcricao.text
    except Exception:
        return

# ---------Fim - Chat e Transcrição-----------------

# ---------Tab Gravar Reunião -----------------------------

# def adiciona_fragmento_audio(frames_de_audio, audio_fragmento):
#   # Processando os frames_de_audio capturados
#    for frame in frames_de_audio:
#        audio = pydub.AudioSegment(
#            data=frame.to_ndarray().tobytes(),
#            sample_width=frame.format.bytes,
#            frame_rate=frame.sample_rate,
#            channels=len(frame.layout.channels)
#        )
        # incrementando os fraguimentos de audios
#        audio_fragmento += audio
#    return audio_fragmento


def tab_gravar_reuniao():
    webrtc_ctx = webrtc_streamer(
        key='recebe_audio',
        mode=WebRtcMode.SENDONLY,
        audio_receiver_size=1024,
        media_stream_constraints={'video': False, 'audio': True},
    )

    if not webrtc_ctx.state.playing:
        st.info('⏯️ Agruardando gravação...')
        return

    # O st.empty, carrega uma variável, temporariamente.
    # Sempre que a variável container recebe um novo valor, o valor anterior é subtituído
    container = st.empty()
    container.markdown('Comece a falar.')
    # Criar um diretório para cada reunião, dentro da pasta 'arquivos'
    pasta_reuniao = PASTA_ARQUIVOS / datetime.now().strftime('%Y_%m_%d_%H_%M_%S')
    pasta_reuniao.mkdir()

    # Estabelecendo um delay entre as transcrições
    ultima_transcricao = time.time()
    transcricao = ''
    # pydub, criando um audio vazio, para ser incrementado, posteriormente com os fremes de audio capturados
    # audio_completo = pydub.AudioSegment.empty()
    # audio_fragmento = pydub.AudioSegment.empty()

    # Após clicar em START, entra num loop infinito, para gravar continuadamente, até clicar no ENTER
    while webrtc_ctx.state.playing:
        if webrtc_ctx.audio_receiver:  # Pronto para captura do audio
            try:
                frames_de_audio = webrtc_ctx.audio_receiver.get_frames(
                    timeout=1)  # Está gravando
            except queue.Empty:  # Se algo dê errado, pausa o processo por um segundo e continua o loop
                time.sleep(0.1)
                continue

            # incrementando audio_completo, para salvamento
            # audio_completo = adiciona_fragmento_audio(frames_de_audio, audio_completo)
            # incrementando audio_fraquimento, para transcriçção
            # audio_fragmento = adiciona_fragmento_audio(frames_de_audio,audio_fragmento)

            if len(audio_fragmento) > 0:
                # Salvando o audio completo
                # audio_completo.export(pasta_reuniao / 'audio.mp3')
                # Salvando e preparando o audio_framento, para transcrição, apenas 15 segundos.
                # Após a transcrição o audio é destruido
                agora = time.time()
                if agora - ultima_transcricao > 15:
                    ultima_transcricao = agora  # Atualiza o time

                    # audio_fragmento.export(pasta_reuniao / 'audio_temp.mp3') #Salvando 15 segundos de audio
                    # transcricao_fragmento = transcreve_audio(pasta_reuniao / 'audio_temp.mp3')

                    # Limita tamnho do prompt
                    MAX_TRANSCRICAO = 20000
                    transcricao += transcricao_fragmento  # Incrementando a transcrição completa
                    # Despresa o início da reunião, considerando o, que o mais impportante, 20000 caracteres
                    transcricao = transcricao[-MAX_TRANSCRICAO:]

                    # se alimpeza falhar asume a trannscrição
                    try:
                        texto_limpo = limpar_transcricao(transcricao)
                    except Exception:
                        texto_limpo = transcricao

                    # Salvando a transcrição
                    salvar_arquivo(pasta_reuniao /
                                   'transcricao.txt', texto_limpo)
                    container.markdown(texto_limpo)  # Exibindo a transcrição
                    # Zera o audio, preparando para um novo recebimento
                    audio_fragmento = pydub.AudioSegment.empty()

    # Salvando o audio completo, a transcrição
    if len(audio_fragmento) > 0:
        audio_completo.export(pasta_reuniao / 'audio.mp3')

# ---------Fim - Tab Reunião -----------------------------

# ---------Tab Selecão -----------------------------


def tab_selecao_reuniao():
    reunioes_dict = listar_reunioes()
    # if len(reunioes_dict) > 0:
    #    reuniao_selecionada = st.selectbox('Selecione uma reunião', list(reunioes_dict.values()))
    # st.divider()
    if not reunioes_dict:
        st.info('Nenhuma reunião encontrada')
        return

    reuniao_selecionada = st.selectbox(
        'Selecione uma reunião', list(reunioes_dict.values()))
    st.divider()
    # ----Lógica de adicionar um título a reunião
    # Pega k (key de reuniao_dict) da reuniao selecionada, se v (value de reuniao_dict) quando v=reuniao selecionada pelo usuario
    reuniao_data = [k for k, v in reunioes_dict.items() if v ==
                    reuniao_selecionada][0]
    # Crianado a pasta que vai abrigar o título da reunião
    pasta_reuniao = PASTA_ARQUIVOS / reuniao_data
    # Se dentro da pasta_reuniao não existie o tilo, avisar
    if not (pasta_reuniao / 'titulo.txt').exists():
        st.warning('Adicione um título.')
        with st.form('form_titulo'):
            titulo_reuniao = st.text_area('Título da reunião')
            submeter = st.form_submit_button('Salvar')
        if submeter:
            salvar_titulo(pasta_reuniao, titulo_reuniao)

    else:  # Arquivo existe, exibir o titulo da reuniao e a transcrição
        titulo = ler_arquivo(pasta_reuniao / 'titulo.txt')
        transcricao = ler_arquivo(pasta_reuniao / 'transcricao.txt')
        resumo = ler_arquivo(pasta_reuniao / 'resumo.txt')
        if resumo == '':
            gerar_resumo(pasta_reuniao)
            resumo = ler_arquivo(pasta_reuniao / 'resumo.txt')

        st.markdown(f'## {titulo}')
        st.header('Resumo:')
        st.markdown(resumo)
        st.header('Transcrição:')
        st.markdown(transcricao)

# ---------Fim - Tab Selecão -----------------------------

# ---------Tab Compartilhar -----------------------------


def tab_compartilhar_reuniao():
    reunioes_dict = listar_reunioes()
    if len(reunioes_dict) > 0:
        reuniao_selecionada = st.selectbox(
            'Selecione uma reunião para compartilhar', list(reunioes_dict.values()))
    st.divider()

# ---------Fim - Tab Compartilhar -----------------------------


def main():
    st.header('Bem-vindo ao Ata🎙️Reunião AI', divider=True)
    # tab_gravar, tab_selecao, tab_compartilhar = st.tabs(['Gravar Reunião', 'Ver transcrições salvas', 'Compartilhar'])
    tab_gravar, tab_selecao = st.tabs(
        ['Gravar Reunião', 'Ver transcrições salvas'])
    with tab_gravar:
        tab_gravar_reuniao()
    with tab_selecao:
        tab_selecao_reuniao()
    # with tab_compartilhar:
    #    tab_compartilhar_reuniao()


if __name__ == '__main__':
    main()
