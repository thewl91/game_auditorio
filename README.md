# Show do Auditório — TV + Apresentador + ESP32 (Firebase)

Quiz interativo e "Qual é a Música" para auditório. A TV mostra o palco e o
placar; o celular do apresentador controla perguntas, músicas e julgamento;
os botões físicos da **ESP32** disparam o buzzer de cada jogador por Wi-Fi.
Tudo sincronizado em tempo real pelo Firebase Realtime Database
(projeto **golagolwl**, o mesmo do Gol a Gol).

## 1. Publicar o site

O site é só o `index.html` (GitHub Pages). Ele já vem com o Firebase
configurado — é só abrir:

- **TV / Palco:** https://thewl91.github.io/game_auditorio/
  → clique em **ABRIR TELA DO PALCO (TV)**.
- **Celular do apresentador:** escaneie o QR Code da TV ou abra o mesmo
  link e toque em **CONECTAR COMO APRESENTADOR**. Não precisa de código:
  a sala é única no Firebase.

## 2. Liberar o caminho /gameshow no Firebase (OBRIGATÓRIO)

O arquivo `firebase-rules.json` **não se aplica sozinho**. Sem este passo,
o site e a ESP32 não conseguem ler/escrever o jogo:

1. Abra https://console.firebase.google.com/project/golagolwl/database/golagolwl-default-rtdb/rules
2. Apague as regras atuais e cole o conteúdo inteiro de `firebase-rules.json`.
3. Clique em **Publish**.

Pronto: os caminhos `/gameshow/estado`, `/gameshow/buzzer`,
`/gameshow/comando` e `/gameshow/som` passam a funcionar.

## 3. Gravar o código na ESP32

Arquivo: `esp32/gameshow-buzzer.ino` (as instruções completas estão no
topo do arquivo, em comentários).

1. No Arduino IDE, instale a placa **ESP32** (Espressif) e a biblioteca
   **WiFiManager** (de tzapu).
2. Selecione a placa **ESP32 Dev Module**, abra o `.ino` e grave na placa.

### Ligação dos botões (sem resistor externo)

| Botão | ESP32 | Ligação |
|---|---|---|
| Jogador 1 (🔴 vermelho) | GPIO 14 | um fio no GPIO 14, outro no GND |
| Jogador 2 (🔵 azul) | GPIO 27 | um fio no GPIO 27, outro no GND |

O código usa pull-up interno: botão apertado = pino em LOW.

### Configurar o Wi-Fi (só na primeira vez)

1. Ligue a ESP32. Ela cria a rede **GameShow-ESP32** (sem senha).
2. Conecte o celular nessa rede — o portal abre sozinho
   (se não abrir, acesse `http://192.168.4.1`).
3. Escolha a sua rede Wi-Fi, digite a senha e salve.
4. Depois disso ela conecta sozinha toda vez que ligar.
   Para trocar de rede: segure o botão **BOOT** da placa por 5 segundos.

## 4. Como testar

1. Abra a TV no modo Palco e o celular como Apresentador.
2. Aperte o botão físico do **Jogador 1** na ESP32: o cartão dele tem que
   piscar em vermelho na TV com "APERTOU PRIMEIRO!" e o LED da ESP32 pisca.
3. Aperte o do **Jogador 2** enquanto o 1 estiver travado: tem que ser
   ignorado (só o primeiro aperto da rodada vale).
4. No celular do apresentador, toque em **ACERTOU (+100)**: o placar da TV
   atualiza na hora.

## 5. Como funciona (resumo técnico)

- **Botão físico** → ESP32 faz `PUT` em
  `.../gameshow/buzzer.json` com `{jogador, apertadoEm}`.
- **Site (TV)** escuta `/gameshow/buzzer` com `onValue` e dispara o
  buzzer do jogador. O estado completo do jogo vai em
  `/gameshow/estado`; os comandos do apresentador vão em
  `/gameshow/comando`; os sons do palco vão em `/gameshow/som`.
- Na mesma rede Wi-Fi, o atraso típico é menor que 200 ms.

## 6. Arquivos

- `index.html` — o jogo completo (Firebase, sem PeerJS).
- `firebase-rules.json` — regras do banco (colar no console, item 2).
- `esp32/gameshow-buzzer.ino` — código da ESP32.
- `README.md` — este arquivo.
