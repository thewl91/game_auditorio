/*
  ============================================================================
  SHOW DO AUDITÓRIO — Buzzer físico com ESP32 (Wi-Fi + Firebase)
  ============================================================================
  O que faz:
    - Liga 2 botões físicos (um por jogador) na ESP32.
    - Quando um botão é apertado, envia na hora para o banco Firebase
      (mesmo do Gol a Gol) e o site do game show dispara o buzzer
      daquele jogador, sem delay perceptível na mesma rede Wi-Fi.

  COMO CONFIGURAR O WI-FI (só na primeira vez):
    1. Ligue a ESP32. Ela cria a rede Wi-Fi "GameShow-ESP32" (sem senha).
    2. Conecte o celular nessa rede. O portal de configuração abre
       sozinho (se não abrir, acesse http://192.168.4.1 no navegador).
    3. Escolha a sua rede Wi-Fi, digite a senha e toque em Salvar.
    4. Pronto! A ESP32 conecta sozinha toda vez que ligar.
    Para trocar de rede depois: conecte o celular na rede "GameShow-ESP32"
    e abra http://192.168.4.1 — a página de trocar o Wi-Fi fica sempre
    no ar, sem precisar de reset. (Ou segure o botão BOOT da placa por
    5 segundos para apagar a senha salva e configurar de novo.)

  LIGAÇÃO DOS BOTÕES (não precisa de resistor externo):
    -------------------------------------------------
    Botão            | ESP32          | Fio
    -----------------|----------------|----------------------
    Jogador 1 (🔴)   | GPIO 14        | um fio no GPIO 14
                     |                | outro fio no GND
    Jogador 2 (🔵)   | GPIO 27        | um fio no GPIO 27
                     |                | outro fio no GND
    -------------------------------------------------
    O código usa pull-up interno: botão apertado = pino em LOW.

  BIBLIOTECAS PARA INSTALAR NO ARDUINO IDE:
    1. Placa "esp32" da Espressif:
       Arquivo > Preferências > URLs adicionais:
       https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
       Depois: Ferramentas > Placa > Gerenciador de Placas > busque "esp32"
       e instale "esp32 by Espressif Systems".
       Placa a selecionar: "ESP32 Dev Module".
    2. Biblioteca WiFiManager (tzapu):
       Sketch > Incluir Biblioteca > Gerenciar Bibliotecas >
       busque "WiFiManager" e instale a de tzapu.
    Não precisa de nenhuma biblioteca do Firebase: o envio é feito
    por HTTPS REST direto (HTTPClient + WiFiClientSecure).

  COMO FUNCIONA (fluxo completo):
    Botão apertado na ESP32
      -> PUT https://golagolwl-default-rtdb.firebaseio.com/gameshow/buzzer.json
         com {"jogador": 1 ou 2, "apertadoEm": <horário do servidor>}
      -> o site (aberto na TV) escuta /gameshow/buzzer em tempo real
         e dispara o buzzer do jogador na hora.

  IMPORTANTE: o caminho /gameshow precisa estar liberado nas regras
  do banco. Cole o arquivo firebase-rules.json deste repositório no
  console do Firebase: Build > Realtime Database > Rules > Publish.
  ============================================================================
*/

#include <WiFi.h>
#include <WiFiManager.h>        // tzapu/WiFiManager — portal cativo de Wi-Fi
#include <HTTPClient.h>
#include <WiFiClientSecure.h>

// ---------------------------------------------------------------------------
// CONFIGURAÇÃO — edite só aqui se precisar
// ---------------------------------------------------------------------------
#define BTN_JOGADOR_1_PIN 14    // Botão Jogador 1 (vermelho)
#define BTN_JOGADOR_2_PIN 27    // Botão Jogador 2 (azul)
#define LED_PIN 2               // LED embutido (GPIO 2 na maioria das placas)
#define BOOT_BUTTON_PIN 0       // Botão BOOT da placa (segurar 5 s apaga o Wi-Fi salvo)

const char* FIREBASE_HOST = "golagolwl-default-rtdb.firebaseio.com";
const char* BUZZER_URL = "https://golagolwl-default-rtdb.firebaseio.com/gameshow/buzzer.json";

const char* AP_NOME = "GameShow-ESP32";  // rede criada na primeira configuração
const unsigned long DEBOUNCE_MS = 20;    // anti-ruído do botão (tátil estabiliza em <10 ms)
const unsigned long BOOT_HOLD_MS = 5000; // segurar BOOT por 5 s para apagar o Wi-Fi

// ---------------------------------------------------------------------------
// ESTADO DOS BOTÕES (debounce por botão)
// ---------------------------------------------------------------------------
struct Botao {
  uint8_t pino;
  uint8_t jogador;
  int ultimoLeitura;             // última leitura crua do pino
  int estadoEstavel;             // estado após debounce (HIGH = solto, LOW = apertado)
  unsigned long ultimaMudanca;   // millis() da última mudança de leitura
};

Botao botoes[2] = {
  { BTN_JOGADOR_1_PIN, 1, HIGH, HIGH, 0 },
  { BTN_JOGADOR_2_PIN, 2, HIGH, HIGH, 0 },
};

WiFiManager wm;

// Conexão HTTPS reaproveitada entre os apertos: abrir uma conexão nova com
// handshake TLS a cada aperto custava ~0,5–1,5 s de delay no botão. O
// cliente fica guardado e só é refeito se a conexão morrer (aí o aperto
// tenta de novo do zero na mesma hora, sem perder o aperto).
WiFiClientSecure clientSeguro;
HTTPClient httpBuzzer;
bool httpBuzzerPronto = false;
unsigned long bootPressionadoDesde = 0;
unsigned long ultimoAvisoWifi = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println("=== SHOW DO AUDITORIO — Buzzer ESP32 ===");

  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  pinMode(BOOT_BUTTON_PIN, INPUT_PULLUP);
  for (uint8_t i = 0; i < 2; i++) {
    pinMode(botoes[i].pino, INPUT_PULLUP);
  }

  // Portal cativo: na primeira vez cria a rede "GameShow-ESP32".
  // Se já houver Wi-Fi salvo, conecta direto sem abrir o portal.
  wm.setConfigPortalTimeout(180); // se ninguém configurar em 3 min, reinicia e tenta de novo
  wm.setAPCallback([](WiFiManager* mgr) {
    Serial.println(">>> Conecte o celular na rede GameShow-ESP32 e configure o Wi-Fi <<<");
    Serial.print(">>> Portal em http://");
    Serial.print(WiFi.softAPIP());
    Serial.println(" <<<");
  });

  Serial.println("Conectando ao Wi-Fi (ou abrindo o portal GameShow-ESP32)...");
  if (!wm.autoConnect(AP_NOME)) {
    Serial.println("Tempo do portal esgotado. Reiniciando...");
    delay(1000);
    ESP.restart();
  }

  Serial.print("Wi-Fi conectado! IP: ");
  Serial.println(WiFi.localIP());
  Serial.println("Botões prontos: GPIO 14 = Jogador 1 | GPIO 27 = Jogador 2");
  piscarLed(2, 150);

  // PORTAL SEMPRE NO AR: a rede "GameShow-ESP32" fica ligada junto com
  // o Wi-Fi da casa, e a página de trocar o Wi-Fi fica sempre
  // disponível em http://192.168.4.1 — sem precisar segurar o BOOT.
  // Quando salvar uma rede nova no portal, a placa reinicia sozinha.
  wm.setSaveConfigCallback([]() {
    Serial.println("Nova rede Wi-Fi salva! Reiniciando para conectar...");
    delay(1000);
    ESP.restart();
  });
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(AP_NOME);
  wm.setConfigPortalTimeout(0); // portal permanente: sem limite de tempo
  wm.startWebPortal();
  Serial.println("Portal Wi-Fi sempre no ar: rede GameShow-ESP32 em http://192.168.4.1");
}

void loop() {
  // O reset de Wi-Fi tem que funcionar mesmo sem conexão (é justamente
  // sem Wi-Fi que ele é necessário), por isso é checado antes de
  // qualquer teste de conexão.
  verificarResetWifi();   // segurar BOOT 5 s apaga a rede salva

  // Portal de Wi-Fi sempre no ar: atende a página de trocar o Wi-Fi
  // e religa o portal se ele tiver fechado.
  wm.startWebPortal();
  wm.process();

  // Se o Wi-Fi cair, tenta reconectar sozinho — mas sem pressa e nunca
  // enquanto alguém estiver usando o portal (a tentativa de reconectar
  // mexe no rádio e pode derrubar quem está na rede GameShow-ESP32).
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - ultimoAvisoWifi > 60000 && WiFi.softAPgetStationNum() == 0) {
      ultimoAvisoWifi = millis();
      Serial.println("Wi-Fi caiu. Tentando reconectar...");
      WiFi.reconnect();
    }
    delay(200);
    return;
  }

  verificarBotoes();      // lê os 2 botões com debounce e envia o aperto
  delay(5);
}

// ---------------------------------------------------------------------------
// BOTÕES: lê com debounce e envia o aperto na borda de descida (apertar)
// ---------------------------------------------------------------------------
void verificarBotoes() {
  for (uint8_t i = 0; i < 2; i++) {
    Botao &b = botoes[i];
    int leitura = digitalRead(b.pino);

    if (leitura != b.ultimoLeitura) {
      b.ultimaMudanca = millis();
      b.ultimoLeitura = leitura;
    }

    if ((millis() - b.ultimaMudanca) > DEBOUNCE_MS && leitura != b.estadoEstavel) {
      b.estadoEstavel = leitura;
      if (leitura == LOW) { // apertou (pull-up: solto = HIGH, apertado = LOW)
        Serial.print("Jogador ");
        Serial.print(b.jogador);
        Serial.println(" APERTOU!");
        enviarBuzzer(b.jogador);
      }
    }
  }
}

// ---------------------------------------------------------------------------
// ENVIO: PUT no Firebase REST -> /gameshow/buzzer
// O site escuta esse caminho em tempo real e dispara o buzzer na hora.
// ---------------------------------------------------------------------------
void enviarBuzzer(uint8_t jogador) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Sem Wi-Fi — aperto não enviado.");
    return;
  }

  // ".sv": "timestamp" faz o próprio servidor do Firebase colocar
  // a hora exata do aperto (o site usa isso para ignorar repetições).
  String payload = "{\"jogador\":" + String(jogador) +
                   ",\"apertadoEm\":{\".sv\":\"timestamp\"}" +
                   ",\"seq\":" + String(millis()) + "}";

  // Primeira vez (ou após falha): abre a conexão HTTPS. Nos apertos
  // seguintes ela é reaproveitada — sem handshake TLS de novo.
  if (!httpBuzzerPronto) {
    clientSeguro.setInsecure(); // sem verificação de certificado (rede local confiável)
    httpBuzzer.setReuse(true);
    httpBuzzer.setTimeout(4000);
    if (!httpBuzzer.begin(clientSeguro, BUZZER_URL)) {
      Serial.println("Falha ao iniciar HTTPS.");
      return;
    }
    httpBuzzer.addHeader("Content-Type", "application/json");
    httpBuzzerPronto = true;
  }

  digitalWrite(LED_PIN, HIGH);
  int codigo = httpBuzzer.PUT(payload);
  if (codigo <= 0) { // conexão reaproveitada morreu: reabre e tenta de novo no mesmo aperto
    httpBuzzer.end();
    httpBuzzerPronto = false;
    clientSeguro.setInsecure();
    httpBuzzer.setReuse(true);
    httpBuzzer.setTimeout(4000);
    if (httpBuzzer.begin(clientSeguro, BUZZER_URL)) {
      httpBuzzer.addHeader("Content-Type", "application/json");
      httpBuzzerPronto = true;
      codigo = httpBuzzer.PUT(payload);
    }
  }
  digitalWrite(LED_PIN, LOW);

  if (codigo == 200) {
    Serial.print("Buzzer do Jogador ");
    Serial.print(jogador);
    Serial.println(" enviado ao Firebase! (HTTP 200)");
    piscarLed(1, 80);
  } else {
    Serial.print("Falha ao enviar buzzer. HTTP ");
    Serial.println(codigo);
    httpBuzzer.end(); // conexão ruim: descarta para reabrir no próximo aperto
    httpBuzzerPronto = false;
    piscarLed(3, 80);
  }
}

// ---------------------------------------------------------------------------
// RESET DE WI-FI: segurar o botão BOOT por 5 s apaga a rede salva
// ---------------------------------------------------------------------------
void verificarResetWifi() {
  if (digitalRead(BOOT_BUTTON_PIN) == LOW) {
    if (bootPressionadoDesde == 0) bootPressionadoDesde = millis();
    if (millis() - bootPressionadoDesde >= BOOT_HOLD_MS) {
      Serial.println("Apagando Wi-Fi salvo e reiniciando...");
      WiFi.disconnect(true); // apaga a rede salva da memória (NVS)
      wm.resetSettings();
      delay(500);
      ESP.restart();
    }
  } else {
    bootPressionadoDesde = 0;
  }
}

void piscarLed(uint8_t vezes, unsigned long intervaloMs) {
  for (uint8_t i = 0; i < vezes; i++) {
    digitalWrite(LED_PIN, HIGH);
    delay(intervaloMs);
    digitalWrite(LED_PIN, LOW);
    delay(intervaloMs);
  }
}
