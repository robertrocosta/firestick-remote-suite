# FireStick Remote Suite (GTK3 + Web/PWA + Tkinter + APK Android sem Gradle)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Java](https://img.shields.io/badge/Android-Java%20Puro%20(sem%20Gradle)-B45309)
![GTK3](https://img.shields.io/badge/Desktop-GTK3%20Tray%20%7C%20Web%20PWA-047857)
![License](https://img.shields.io/badge/Licen%C3%A7a-MIT-6D28D9)

> **English Summary:** Cross-platform Amazon Fire TV Stick remote control suite over ADB TCP (`5555`), featuring a shared Python core, a GTK3 XFCE top-bar popover tray, a zero-dependency Web/PWA server, a Tkinter desktop GUI, and a pure-Java native Android APK (`AdbClient` + `AdbCrypto` RSA) built without Gradle or Android Studio.

---

## 1. Problema e Solução

Controlar um Fire TV Stick em rede local a partir de ambientes Linux ARM64 (XFCE/PRoot) e tablets Android sem depender de aplicativos pesados ou SDKs completos de build exige uma arquitetura leve e unificada:
- **Descoberta automática na sub-rede** por varredura TCP concorrente na porta ADB (`5555`);
- **Energia inteligente (`Sleep`/`Wakeup`):** consulta `dumpsys power | grep mWakefulness=` para alternar diretamente entre `KEYCODE_SLEEP` (`223`) e `KEYCODE_WAKEUP` (`224`) quando `KEYCODE_POWER` é interceptado pelo controle IR do equipamento;
- **Abertura precisa de apps TV:** priorização da categoria `LEANBACK_LAUNCHER` (evitando fallback indevido para navegador em apps como Prime Video) com atalhos para Prime Video, YouTube, Disney+, Globoplay e Sky+;
- **Compilação Android standalone sem Gradle:** `android/build_apk.py` gera *stubs* mínimos (`framework_stub.apk` + `gen_stubs.py`), renderiza ícones via **PyGObject (`GdkPixbuf`)**, compila Java com `ecj`, converte bytecode via `dx.jar`, empacota recursos com `aapt` / `aapt2`, alinha com `zipalign` e assina via `apksigner`.

---

## 2. Arquitetura do Projeto

```text
firestick-remote-suite/
├── firetv_core.py          # Núcleo ADB TCP compartilhado, scan de sub-rede, keycodes e apps
├── firetv_tray.py          # Popover GTK3 integrado à barra superior do XFCE
├── firetv_web.py           # Servidor HTTP ThreadingHTTPServer + PWA (/manifest.webmanifest)
├── firetv_tk.py            # Interface desktop leve em Tkinter
├── web/index.html          # Front-end responsivo zero-dependência
└── android/
    ├── AndroidManifest.xml
    ├── build_apk.py        # Pipeline próprio de compilação e assinatura de APK sem Gradle
    ├── gen_stubs.py        # Gerador de stubs Android para compilação leve
    └── src/com/beet/firestickremote/
        ├── AdbClient.java  # Implementação própria do protocolo ADB sobre socket TCP
        ├── AdbCrypto.java  # Autenticação RSA ADB
        └── MainActivity.java
```

---

## 3. Stack Técnica

- **Backend / Desktop:** Python (`stdlib`, `socket`, `ipaddress`, `concurrent.futures`, `ThreadingHTTPServer`), GTK3 (`PyGObject`), Tkinter
- **Web / PWA:** HTML5, CSS3, JavaScript puro, Web App Manifest
- **Android / Mobile:** Java, protocolo ADB TCP, criptografia RSA (`AdbCrypto`), toolchain CLI (`ecj`, `dx`, `aapt`, `aapt2`, `zipalign`, `apksigner`, `PyGObject/GdkPixbuf`)

---

## 4. Como Executar

```bash
# Modo Web / PWA (usa apenas stdlib Python)
python3 firetv_web.py --port 8765

# Modo Desktop Tkinter
python3 firetv_tk.py

# Modo Barra Superior GTK3 (requer PyGObject / AppIndicator)
python3 firetv_tray.py
```

Para compilar o APK Android localmente (Linux com `ecj`, `aapt`, `aapt2`, `zipalign`, `apksigner`, `dalvikvm64`, `PyGObject` e `dx.jar` em `android/tools/`):
```bash
python3 android/build_apk.py
```

---

## 5. Sanitização Aplicada

- IPs reais da rede doméstica substituídos por placeholders (`192.168.1.100` / `192.168.x.x`) e `.env.example`.
- Removidos binários compilados (`build/`, `.apk`, `.dex`, `.class`), ferramentas proprietárias/pesadas e chaves privadas de assinatura.

---

## 6. Licença

Código distribuído sob licença **MIT**.
