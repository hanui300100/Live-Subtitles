# 실시간 자막 번역기 (SubTrans)

PC에서 나오는 소리(유튜브, 게임, 회의, 방송)나 마이크 소리를 **실시간으로 받아 적고 번역해서**
화면 위에 자막으로 띄워 주는 Windows 프로그램입니다.

음성 인식은 OpenAI Whisper 모델로 **내 PC 안에서** 처리하고, 번역은 Google / DeepL / LLM(ChatGPT 등) 중에서 고를 수 있습니다.
NVIDIA는 물론 **AMD·Intel 그래픽카드 가속**도 지원합니다.

> Real-time speech-to-subtitle translator for Windows. Local Whisper speech recognition (CPU, NVIDIA CUDA, AMD/Intel Vulkan),
> translation via Google / DeepL / OpenAI-compatible LLMs, always-on-top subtitle overlay. The UI is in Korean.

![자막 창 예시: 영어 영상에 한국어 번역 자막](docs/images/overlay.png)

---

## 목차

1. [주요 기능](#주요-기능)
2. [시스템 요구 사항](#시스템-요구-사항)
3. [설치와 첫 실행](#설치와-첫-실행)
4. [사용법](#사용법)
5. [설정 안내](#설정-안내)
6. [GPU 가속 설정](#gpu-가속-설정)
7. [상황별 추천 설정](#상황별-추천-설정)
8. [문제 해결 (FAQ)](#문제-해결-faq)
9. [개인정보와 보안](#개인정보와-보안)
10. [파일 위치와 삭제 방법](#파일-위치와-삭제-방법)
11. [동작 방식과 참고 성능](#동작-방식과-참고-성능)
12. [개발자용 정보](#개발자용-정보)
13. [사용한 오픈소스](#사용한-오픈소스)
14. [면책 조항과 라이선스](#면책-조항과-라이선스)

---

## 주요 기능

- **어떤 소리든 자막으로**: 스피커/헤드폰으로 나오는 PC 소리 전체(WASAPI 루프백) 또는 마이크 입력
- **로컬 음성 인식**: Whisper 모델이 내 PC에서 돌아가므로 음성이 외부로 나가지 않습니다
- **빠른 반응**: 말하는 도중에도 자막이 나타나고(파란 글씨), 문장이 끝나면 더 정확한 결과로 확정됩니다
- **GPU 가속**: NVIDIA(CUDA), AMD / Intel(Vulkan) 그래픽카드 지원
- **번역 엔진 선택**: Google 번역(무료, 설정 불필요), DeepL, LLM(OpenAI · DeepSeek · Ollama), 번역 안 함
- **완전 오프라인도 가능**: Ollama(로컬 LLM)를 쓰거나 '번역 안 함'을 고르면 인터넷 없이 동작
- **19개 언어** + 말하는 언어 자동 감지 (영어, 한국어, 일본어, 중국어, 스페인어, 프랑스어, 독일어, 러시아어 등)
- **자막 창**: 항상 위에 표시, 반투명 배경, 드래그로 이동, 크기 조절, 글꼴·색·투명도 변경
- **클릭 통과 잠금**: 자막 창을 잠그면 마우스 클릭이 창을 통과해서 게임이나 영상 조작을 방해하지 않습니다
- **자막 기록**: 지나간 자막을 다시 보고 TXT / SRT(자막 파일)로 저장
- **전역 단축키**와 **트레이 아이콘** 메뉴

## 시스템 요구 사항

| 항목 | 필요 사양 |
|---|---|
| 운영체제 | Windows 10 / 11 (64비트) |
| Python | 3.11 이상 (**3.12 권장**, 3.12에서 테스트됨) |
| 메모리 | 8GB 이상 권장 |
| 디스크 | 약 1.5GB 이상 (프로그램 실행 환경 약 500MB + 음성 인식 모델 75MB~3GB) |
| CPU | 최근 4코어 이상 권장 (GPU 없이도 동작) |
| GPU (선택) | NVIDIA (CUDA) 또는 Vulkan을 지원하는 AMD Radeon / Intel Arc·내장 그래픽 |
| 인터넷 | 설치와 모델 다운로드 때 필요. 번역(Google / DeepL / OpenAI / DeepSeek)에도 필요 |

---

## 설치와 첫 실행

### 1단계: Python 설치 (처음 한 번)

1. [python.org/downloads](https://www.python.org/downloads/)에서 **Python 3.12**를 내려받아 설치합니다.
2. 설치 첫 화면에서 **"Add python.exe to PATH"** 를 꼭 체크하세요.

> 이미 Python이 있다면 건너뛰어도 됩니다. 여러 버전이 설치되어 있으면 3.12를 우선 사용합니다.

### 2단계: 프로그램 내려받기

**방법 A: ZIP으로 받기 (쉬움)**

1. 이 저장소 페이지 위쪽의 초록색 **Code** 버튼 → **Download ZIP**
2. 받은 ZIP 파일을 **우클릭 → 속성 → 아래쪽 "차단 해제" 체크 → 확인** (실행할 때 보안 경고를 줄여 줍니다)
3. 원하는 폴더에 압축을 풉니다 (예: `D:\SubTrans`)

**방법 B: git 사용**

```powershell
git clone https://github.com/hanui300100/Live-Subtitles.git
```

### 3단계: 설치 (처음 한 번)

압축을 푼 폴더에서 **`setup.bat`** 을 더블클릭합니다.

- 필요한 프로그램 부품(약 500MB)을 내려받아 `%USERPROFILE%\SubTrans\venv` 에 설치합니다. 몇 분 걸립니다.
- 끝나면 `Setup complete.` 가 나옵니다. 아무 키나 눌러 창을 닫으세요.
- 보안 경고 창이 뜨면 **실행**을 누르세요. ("Windows의 PC 보호" 창이라면 **추가 정보 → 실행**)

### 4단계: 실행

**`run.bat`** 을 더블클릭합니다.

- 화면 아래쪽에 반투명한 **자막 창**이 나타나고, 작업 표시줄 오른쪽 트레이에 파란색 **"자"** 아이콘이 생깁니다.
- 자막 창에 마우스를 올려 **▶** 를 누르거나 **Ctrl+Alt+S** 를 누르면 자막이 시작됩니다.
- **처음 시작할 때는** 음성 인식 모델을 내려받습니다(기본 small 모델 약 470MB + 미리보기용 base 모델 약 140MB).
  자막 창에 노란 글씨로 진행 상황이 표시되며, 다음부터는 바로 시작됩니다.
- 유튜브 영상 등을 재생해 보세요. 자막이 나오면 설치 완료입니다.

> 바탕 화면에서 바로 실행하고 싶다면 `run.bat` 을 우클릭 → **바로 가기 만들기** 후 바탕 화면으로 옮기세요.

---

## 사용법

### 자막 창

![도구 막대가 보이는 자막 창](docs/images/overlay_toolbar.png)

자막 창에 **마우스를 올리면** 오른쪽 위에 도구 막대가 나타납니다.

| 버튼 | 기능 |
|---|---|
| ▶ / ■ | 자막 시작 / 정지 |
| 📜 | 자막 기록 창 열기 |
| ⚙ | 설정 열기 |
| 🔒 | 잠금 (클릭 통과) |
| — | 자막 창 숨기기 |

- **이동**: 자막 창을 마우스로 끌어서 옮깁니다.
- **크기 조절**: 오른쪽 아래 모서리를 끌어서 조절합니다. 창을 키우면 더 많은 문장이 보입니다.
- **더블클릭**하면 설정 창이 열립니다.
- 위치와 크기는 자동으로 저장됩니다. 창이 화면 밖으로 사라졌다면 트레이 메뉴의 **자막 창 위치 초기화**를 누르세요.

**글자 색의 의미** (기본 색상 기준)

| 색 | 의미 |
|---|---|
| 흰색 (큰 글씨) | 번역된 자막 |
| 회색 (작은 글씨) | 원문 (들린 말 그대로) |
| 파란색 | 지금 말하고 있는 문장 (계속 바뀔 수 있음) |
| `…` | 번역을 기다리는 중 |
| 노란색 | 모델 준비 등 상태 안내 |
| 빨간색 | 오류 메시지 |

> **확정된 자막이 잠시 뒤 살짝 바뀌는 것은 정상입니다.** 먼저 빠른 모델의 결과를 보여 주고,
> 뒤에서 더 정확한 모델로 다시 인식해 결과가 다르면 교체합니다([빠른 미리보기](#음성-인식)).

### 잠금 (클릭 통과)

게임을 하거나 영상을 조작할 때 자막 창이 방해되면 **🔒** 를 누르세요.
잠긴 동안에는 마우스 클릭이 자막 창을 그대로 통과합니다. 잠금 상태에서는 도구 막대도 나타나지 않습니다.

**잠금 해제**: **Ctrl+Alt+L** 또는 트레이 아이콘 우클릭 → **자막 창 잠금 (클릭 통과)** 체크 해제

### 단축키

프로그램이 실행 중이면 어느 창에서든 동작합니다.

| 단축키 | 기능 |
|---|---|
| **Ctrl+Alt+S** | 자막 시작 / 정지 |
| **Ctrl+Alt+L** | 자막 창 잠금 / 해제 |
| **Ctrl+Alt+H** | 자막 창 숨기기 / 보이기 |

> 다른 프로그램이 같은 단축키를 쓰고 있으면 등록되지 않고, 시작할 때 트레이 알림으로 알려 줍니다.

### 트레이 아이콘 메뉴

작업 표시줄 오른쪽(시계 옆, 안 보이면 **^** 를 눌러 펼치기)의 파란색 **"자"** 아이콘을 **우클릭**하면 전체 메뉴가 나옵니다.

- **자막 시작 / 자막 정지**
- **자막 창 숨기기 / 보이기**
- **자막 창 잠금 (클릭 통과)**
- **화면 자막 지우기**: 자막 창의 글자만 지웁니다 (기록은 남음)
- **자막 창 위치 초기화**: 화면 아래 가운데로 되돌립니다
- **자막 기록…** / **설정…**
- **단축키**: 단축키 목록 보기
- **종료**: 프로그램 끄기 (자막 창의 — 버튼은 숨기기만 합니다)

아이콘을 클릭하면 숨긴 자막 창이 다시 나타나고, 더블클릭하면 설정이 열립니다.

### 자막 기록

![자막 기록 창](docs/images/history.png)

도구 막대의 **📜** 또는 트레이 메뉴 **자막 기록…** 에서 엽니다.

| 버튼 | 기능 |
|---|---|
| 복사 | 전체 기록을 시간과 함께 클립보드에 복사 |
| TXT 저장 | 텍스트 파일로 저장 |
| SRT 저장 | 동영상 자막 파일(.srt)로 저장 (원문 + 번역) |
| 기록 지우기 | 기록 전체 삭제 |

> 기록은 **프로그램을 끄면 사라집니다.** 필요하면 끄기 전에 저장하세요.

---

## 설정 안내

자막 창 **⚙** 버튼, 자막 창 더블클릭, 또는 트레이 메뉴 **설정…** 으로 엽니다.
**적용**을 누르면 바로 반영되고, 자막이 켜져 있으면 필요할 때 자동으로 다시 시작합니다.

### 오디오

![설정 - 오디오](docs/images/settings_audio.png)

| 항목 | 설명 |
|---|---|
| 입력 소스 | **시스템 소리**: 스피커/헤드폰으로 나오는 모든 소리 (유튜브, 게임, 회의 앱 등)<br>**마이크**: 내 목소리 |
| 장치 | 보통은 **기본 장치**. 소리가 나오는 장치가 여러 개일 때 직접 고릅니다 |

> 한 번에 하나의 소스만 들을 수 있습니다. 화상 회의에서 상대방 말을 자막으로 보려면 **시스템 소리**를 고르세요.

### 음성 인식

![설정 - 음성 인식](docs/images/settings_stt.png)

| 항목 | 기본값 | 설명 |
|---|---|---|
| 말하는 언어 | 자동 감지 | 영상의 언어를 알면 **직접 지정**하세요. 더 정확하고 빨라집니다 |
| Whisper 모델 | small | 클수록 정확하지만 느립니다 (아래 표 참고) |
| 연산 장치 | 자동 | CPU / AMD·Intel GPU (Vulkan) / NVIDIA GPU (CUDA). [GPU 가속 설정](#gpu-가속-설정) 참고 |
| GPU 번호 | 0 | 그래픽카드가 여러 개일 때만 바꿉니다 (0 = 첫 번째) |
| 빠른 미리보기 | 켬 | 말하는 중의 자막은 작은 모델로 빠르게, 확정 자막은 위에서 고른 모델로 정확하게 처리합니다 |
| 실시간 갱신 주기 | 0.4초 | 말하는 중의 자막을 얼마나 자주 고칠지. 컴퓨터가 버거워하면 늘리세요 |
| 문장 끝 판단 (무음 길이) | 600ms | 이만큼 조용하면 문장이 끝난 것으로 봅니다 |
| 문장 최대 길이 | 12초 | 쉬지 않고 계속 말해도 이 길이에서 끊어 확정합니다 |
| 음성 감지 음량 기준 | 0.0060 | 이보다 작은 소리는 무시합니다. 조용할 때 이상한 문장이 뜨면 올리고, 작은 소리를 못 알아들으면 내리세요 |

**Whisper 모델 비교** (처음 사용할 때 한 번만 자동으로 내려받습니다)

| 모델 | 다운로드 크기 (CPU / NVIDIA) | 다운로드 크기 (AMD·Intel GPU) | 특징 |
|---|---|---|---|
| tiny | 약 75MB | 약 78MB | 가장 빠름, 정확도 낮음 |
| base | 약 140MB | 약 148MB | 빠름. CPU 빠른 미리보기용 |
| **small** | 약 470MB | 약 488MB | **기본값.** 속도와 정확도의 균형 |
| medium | 약 1.5GB | 약 823MB | 정확, CPU에서는 느림 |
| large-v3-turbo | 약 1.6GB | 약 874MB | 매우 정확, **GPU 권장** |
| large-v3 | 약 3.1GB | 약 1.1GB | 최고 정확도, GPU 필요 |

> 빠른 미리보기용 작은 모델은 CPU에서는 base, AMD·Intel GPU에서는 small을 씁니다.
> 고른 모델이 미리보기 모델보다 크지 않으면(예: CPU에서 base) 미리보기 없이 하나의 모델만 씁니다.
> NVIDIA(CUDA)는 충분히 빨라서 미리보기를 쓰지 않습니다.

### 번역

![설정 - 번역](docs/images/settings_translate.png)

| 항목 | 설명 |
|---|---|
| 번역 엔진 | Google 번역 / DeepL API / LLM / 번역 안 함 (원문만) |
| 번역할 언어 | 자막을 어떤 언어로 볼지 (기본: 한국어) |
| 말하는 도중의 문장도 번역 | 켜면 파란 글씨(인식 중) 문장도 미리 번역합니다. 더 빠르지만 API 호출이 늘어납니다 |

**번역 엔진별 준비 방법**

| 엔진 | 준비 | 특징 |
|---|---|---|
| **Google 번역** | 필요 없음 | 무료. 비공식 무료 주소를 쓰므로 많이 쓰면 일시적으로 막히거나 언젠가 동작하지 않을 수 있습니다 |
| **DeepL** | API 키 입력 | 자연스러운 번역. 무료 플랜 월 50만 자 |
| **LLM** | 주소·키·모델 입력 (프리셋 제공) | 앞 문장의 문맥까지 고려해 가장 자연스럽습니다 |
| **번역 안 함** | 필요 없음 | 원문 자막만 표시 (받아쓰기 용도) |

<details>
<summary><b>DeepL API 키 발급 방법</b></summary>

1. [deepl.com/pro-api](https://www.deepl.com/pro-api) 에서 **DeepL API Free** 가입 (결제 수단 등록이 필요할 수 있음)
2. 계정 메뉴 → **API 키** 에서 키 복사
3. 설정 › 번역 › 번역 엔진을 **DeepL API** 로 바꾸고 **DeepL API 키** 칸에 붙여 넣기

무료 키는 `:fx` 로 끝나며, 프로그램이 알아서 무료/유료 서버를 구분합니다.
</details>

<details>
<summary><b>LLM (OpenAI / DeepSeek) 사용 방법</b></summary>

1. 번역 엔진을 **LLM** 으로 바꿉니다.
2. **LLM 프리셋**에서 OpenAI 또는 DeepSeek 을 고르면 주소와 모델이 채워집니다.
   - OpenAI: `https://api.openai.com/v1`, `gpt-4o-mini`
   - DeepSeek: `https://api.deepseek.com/v1`, `deepseek-chat`
3. 해당 서비스에서 발급한 API 키를 **LLM API 키**에 붙여 넣습니다. (사용량만큼 요금이 나옵니다)

OpenAI 호환 API(`/chat/completions`)를 제공하는 다른 서비스도 주소와 모델 이름만 바꾸면 쓸 수 있습니다.
</details>

<details>
<summary><b>Ollama로 완전 오프라인 번역하기</b></summary>

1. [ollama.com](https://ollama.com) 에서 Ollama를 설치합니다.
2. 터미널(PowerShell)에서 번역용 모델을 내려받습니다 (약 4.7GB):
   ```powershell
   ollama pull qwen2.5:7b
   ```
3. 설정 › 번역 › 번역 엔진 **LLM**, 프리셋 **Ollama (로컬)** 선택 (`http://localhost:11434/v1`, `qwen2.5:7b`)
4. **LLM API 키는 비워 둡니다.**

음성 인식과 번역이 모두 내 PC에서 처리되므로 인터넷이 없어도 됩니다. 번역 속도는 PC 성능(특히 GPU)에 따라 다릅니다.
</details>

### 자막 모양

![설정 - 자막 모양](docs/images/settings_style.png)

| 항목 | 설명 |
|---|---|
| 표시 방식 | 원문 + 번역 / 번역만 / 원문만 |
| 글꼴, 글자 크기 | 번역 글자 크기 기준. 원문은 그 70% 크기로 표시됩니다 |
| 표시할 줄 수 | 동시에 보여 줄 문장 수 (창 높이가 모자라면 오래된 문장부터 숨김) |
| 정렬 | 가운데 / 왼쪽 |
| 글자색 | 번역, 원문, 인식 중 글자색을 각각 지정 |
| 배경색, 배경 불투명도 | 0%로 하면 배경 없이 글자만 보입니다 |
| 프로그램을 켜면 바로 자막 시작 | 실행하자마자 ▶ 를 누른 것처럼 시작 |

---

## GPU 가속 설정

GPU를 쓰면 더 큰(정확한) 모델도 빠르게 돌릴 수 있습니다. 설정 › 음성 인식 › **연산 장치**에서 고릅니다.

| 연산 장치 | 엔진 | 지원 그래픽카드 |
|---|---|---|
| 자동 | NVIDIA + CUDA 라이브러리가 갖춰져 있으면 GPU, 아니면 CPU | — |
| CPU | faster-whisper | 모든 PC |
| AMD / Intel GPU (Vulkan) | whisper.cpp + Vulkan | AMD Radeon, Intel Arc·내장 그래픽, NVIDIA 등 Vulkan 지원 GPU |
| NVIDIA GPU (CUDA) | faster-whisper + CUDA | NVIDIA 만 (추가 설치 필요) |

### AMD / Intel 그래픽카드 (Vulkan)

1. 그래픽 드라이버를 최신 버전으로 업데이트합니다 (AMD Adrenalin / Intel Arc 드라이버).
2. 연산 장치를 **AMD / Intel GPU (Vulkan)** 로 바꾸고 **적용**합니다.
3. 자막을 시작하면 처음 한 번 다음 파일을 자동으로 내려받습니다.
   - **GPU 런타임** (약 37MB): 오픈소스 [Whisper.net](https://github.com/sandrohanea/whisper.net)의
     `Whisper.net.Runtime.Vulkan 1.9.1` 패키지(whisper.cpp v1.8.5 기반, MIT 라이선스)를 NuGet에서 받습니다.
     내려받은 파일이 프로그램에 고정된 **SHA-256 해시와 일치할 때만** 사용합니다.
   - **GPU용 모델**: whisper.cpp 형식 모델을 Hugging Face [`ggerganov/whisper.cpp`](https://huggingface.co/ggerganov/whisper.cpp)에서 받습니다.

**추천**: 빠른 반응을 원하면 **small**, 정확도를 원하면 **large-v3-turbo + 빠른 미리보기**.

> Vulkan 방식은 NVIDIA 그래픽카드에서도 동작하므로, CUDA 설치가 번거롭다면 NVIDIA 사용자도 이 방식을 쓸 수 있습니다.

### NVIDIA 그래픽카드 (CUDA)

faster-whisper의 CUDA 가속에는 NVIDIA의 **cuBLAS**와 **cuDNN 9** 라이브러리가 필요합니다(용량 문제로 기본 설치에 포함하지 않음).

1. 그래픽 드라이버를 최신 버전으로 업데이트합니다.
2. PowerShell에서 다음 명령을 실행합니다 (약 1.2GB 다운로드):
   ```powershell
   & "$env:USERPROFILE\SubTrans\venv\Scripts\python.exe" -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
   ```
3. 프로그램을 **종료했다가 다시 실행**하고, 연산 장치를 **자동** 또는 **NVIDIA GPU (CUDA)** 로 둡니다.
4. 자막을 시작한 뒤 트레이 아이콘에 마우스를 올려 `음성 인식: … @ NVIDIA GPU` 로 나오면 성공입니다.

**추천**: **large-v3-turbo** (NVIDIA는 빠른 미리보기 없이도 충분히 빠릅니다).

> 라이브러리가 없으면 **자동**은 CPU로 동작하고, **NVIDIA GPU (CUDA)** 를 직접 고르면 설치 방법을 안내하는 오류가 나옵니다.
> 잘 안 되면 **AMD / Intel GPU (Vulkan)** 를 고르세요. NVIDIA에서도 동작합니다.

### 지금 어떤 장치로 동작하는지 확인하기

자막이 켜진 상태에서 트레이 아이콘에 마우스를 올리면 다음처럼 보입니다.

```
실시간 자막 번역기 — 듣는 중: 스피커
음성 인식: small @ GPU: AMD Radeon ...
```

---

## 상황별 추천 설정

| 내 PC | 연산 장치 | 모델 | 빠른 미리보기 |
|---|---|---|---|
| 일반 노트북·데스크톱 (GPU 없음) | CPU (또는 자동) | **small** (기본값) | 켬 |
| 오래되거나 느린 PC | CPU | **base** 또는 tiny | 상관없음 |
| NVIDIA 그래픽카드 | NVIDIA GPU (CUDA) | **large-v3-turbo** | — |
| AMD / Intel 그래픽카드 (빠른 반응) | AMD / Intel GPU (Vulkan) | **small** | 상관없음 |
| AMD / Intel 그래픽카드 (정확도 우선) | AMD / Intel GPU (Vulkan) | **large-v3-turbo** | 켬 |

**공통 팁**

- 영상의 언어를 안다면 **말하는 언어**를 직접 지정하세요 (예: 일본 애니메이션 → 일본어). 더 정확하고 빠릅니다.
- 자막이 늦게 나오면: 더 작은 모델 → GPU 사용 → 실시간 갱신 주기 늘리기 순서로 시도하세요.
- 자막이 부정확하면: 더 큰 모델을 고르거나 말하는 언어를 지정하세요.
- 번역이 어색하면: 번역 엔진을 DeepL 이나 LLM으로 바꿔 보세요.

---

## 문제 해결 (FAQ)

<details>
<summary><b>자막이 전혀 안 나와요</b></summary>

- 소리가 실제로 나오는 스피커/헤드폰이 **Windows 기본 출력 장치**인지 확인하거나, 설정 › 오디오 › **장치**에서 그 장치를 직접 고르세요.
- 이어폰·블루투스 헤드셋을 새로 연결했다면 자막을 **정지 → 시작** 하세요.
- 소리가 아주 작으면 설정 › 음성 인식 › **음성 감지 음량 기준**을 낮춰 보세요 (예: 0.003).
- 처음 시작할 때는 모델을 내려받는 동안(노란 글씨) 자막이 나오지 않습니다.
</details>

<details>
<summary><b>마이크를 골랐는데 인식이 안 돼요</b></summary>

Windows 설정 › 개인 정보 및 보안 › **마이크** 에서 **"데스크톱 앱이 마이크에 액세스하도록 허용"** 을 켜세요.
</details>

<details>
<summary><b>아무 말도 안 했는데 "시청해 주셔서 감사합니다" 같은 이상한 문장이 떠요</b></summary>

Whisper 모델이 잡음이나 배경음을 말로 착각하는 현상입니다. 자주 나오는 문구는 프로그램이 걸러 내지만, 계속 나오면
설정 › 음성 인식 › **음성 감지 음량 기준**을 올리세요 (예: 0.01 ~ 0.02). 말하는 언어를 직접 지정하는 것도 도움이 됩니다.
</details>

<details>
<summary><b>자막이 너무 늦게 나와요</b></summary>

- 더 작은 모델(small → base)을 고르세요.
- GPU가 있다면 [GPU 가속](#gpu-가속-설정)을 켜세요.
- **빠른 미리보기**가 켜져 있는지 확인하세요.
- 말하는 언어를 직접 지정하세요 (자동 감지 시간이 줄어듭니다).
</details>

<details>
<summary><b>확정된 자막이 몇 초 뒤에 바뀌어요</b></summary>

정상 동작입니다. 빠른 미리보기 모델의 결과를 먼저 보여 주고, 더 정확한 모델의 결과가 나오면 교체합니다.
바뀌는 게 싫다면 빠른 미리보기를 끄세요 (대신 자막이 늦게 확정됩니다).
</details>

<details>
<summary><b>"번역 오류: Google HTTP 429" 같은 빨간 메시지가 떠요</b></summary>

Google 무료 번역을 너무 많이 써서 일시적으로 막힌 것입니다. 잠시 기다리거나, **말하는 도중의 문장도 번역**을 끄거나,
DeepL / LLM으로 바꾸세요. DeepL 은 `HTTP 403` 이면 API 키를 확인하고, LLM은 `HTTP 401` 이면 API 키를 확인하세요.
</details>

<details>
<summary><b>전체 화면 게임 위에 자막이 안 보여요</b></summary>

'전체 화면(독점)' 모드에서는 다른 창이 위에 그려지지 않습니다. 게임 설정에서 **창 모드** 또는 **테두리 없는 창 모드(전체 창 모드)** 로 바꾸세요.
</details>

<details>
<summary><b>자막 창이 클릭되지 않아요 / 도구 막대가 안 나와요</b></summary>

자막 창이 **잠금(클릭 통과)** 상태입니다. **Ctrl+Alt+L** 을 누르거나 트레이 메뉴에서 잠금을 해제하세요.
</details>

<details>
<summary><b>자막 창이 사라졌어요</b></summary>

- 숨겨진 상태일 수 있습니다: **Ctrl+Alt+H** 또는 트레이 아이콘 클릭
- 화면 밖으로 나갔다면: 트레이 메뉴 → **자막 창 위치 초기화**
</details>

<details>
<summary><b>단축키가 동작하지 않아요</b></summary>

다른 프로그램이 같은 단축키(Ctrl+Alt+S / L / H)를 먼저 쓰고 있을 수 있습니다. 시작할 때 트레이 알림으로 실패한 단축키를 알려 줍니다.
그 프로그램의 단축키를 바꾸거나, 도구 막대와 트레이 메뉴를 사용하세요.
</details>

<details>
<summary><b>"이미 실행 중입니다" 라는 창이 떠요</b></summary>

프로그램은 하나만 실행됩니다. 작업 표시줄 오른쪽 트레이(**^** 안쪽)에서 파란색 **"자"** 아이콘을 찾아보세요.
</details>

<details>
<summary><b>AMD / Intel GPU: "Vulkan 으로 쓸 수 있는 GPU 를 찾지 못했습니다"</b></summary>

그래픽 드라이버를 최신으로 업데이트하세요. 그래픽카드가 여러 개(내장 + 외장)라면 **GPU 번호**를 0, 1로 바꿔 보세요.
</details>

<details>
<summary><b>NVIDIA GPU: "NVIDIA GPU(CUDA)를 쓰려면 cuBLAS·cuDNN 라이브러리를 설치하세요"</b></summary>

[NVIDIA 그래픽카드 (CUDA)](#nvidia-그래픽카드-cuda) 의 설치 명령을 실행한 뒤 프로그램을 다시 시작하세요.
또는 연산 장치를 **AMD / Intel GPU (Vulkan)** 로 바꾸세요.
</details>

<details>
<summary><b>setup.bat 이 실패해요</b></summary>

- `Python 3.11 or newer is required` 가 나오면 [1단계](#1단계-python-설치-처음-한-번)대로 Python을 설치하세요 ("Add python.exe to PATH" 체크).
- 명령을 실행하면 Microsoft Store가 열린다면, Store의 Python 바로 가기가 잡힌 것입니다. python.org 에서 Python을 설치하세요.
- 인터넷 연결과 디스크 여유 공간을 확인한 뒤 다시 실행하세요.
- 그래도 안 되면 `%USERPROFILE%\SubTrans\venv` 폴더를 지우고 `setup.bat` 을 다시 실행하세요.
</details>

<details>
<summary><b>실행해도 아무 창이 안 떠요</b></summary>

`%USERPROFILE%\SubTrans\log.txt` 에 오류 내용이 기록됩니다. 이슈를 올릴 때 이 내용을 함께 붙여 주세요.
</details>

<details>
<summary><b>인터넷 없이도 쓸 수 있나요?</b></summary>

네. 한 번 내려받은 음성 인식 모델은 PC에 저장되어 오프라인에서도 동작합니다.
번역은 **Ollama(로컬 LLM)** 를 쓰거나 **번역 안 함**을 고르면 인터넷 없이 쓸 수 있습니다.
</details>

---

## 개인정보와 보안

- **음성은 PC 밖으로 나가지 않습니다.** 음성 인식은 전부 내 PC에서 처리됩니다.
- **인식된 문장(텍스트)은 고른 번역 서비스로 전송됩니다**: Google / DeepL / OpenAI / DeepSeek 등.
  민감한 대화라면 **Ollama** 또는 **번역 안 함**을 쓰세요.
- **API 키는** `%USERPROFILE%\SubTrans\settings.json` 에 **암호화 없이** 저장됩니다. 이 파일을 다른 사람과 공유하지 마세요.
- 프로그램이 인터넷에 접속하는 경우는 다음뿐입니다. 사용 통계나 로그를 따로 보내지 않습니다.
  - 음성 인식 모델 다운로드 (Hugging Face)
  - AMD / Intel GPU 런타임 다운로드 (NuGet, SHA-256 검증)
  - 번역 요청 (고른 번역 서비스)
- 자막 기록은 메모리에만 있다가 프로그램을 끄면 사라집니다 (직접 저장한 파일 제외).

---

## 파일 위치와 삭제 방법

| 무엇 | 위치 |
|---|---|
| 프로그램 코드 | 압축을 푼 폴더 (`subtrans\`, `setup.bat`, `run.bat`) |
| Python 실행 환경 | `%USERPROFILE%\SubTrans\venv\` |
| 음성 인식 모델 | `%USERPROFILE%\SubTrans\models\` (GPU용은 `models\ggml\`) |
| GPU(Vulkan) 런타임 | `%USERPROFILE%\SubTrans\runtime\` |
| 다운로드 캐시 | `%USERPROFILE%\SubTrans\hf\` |
| 설정 | `%USERPROFILE%\SubTrans\settings.json` |
| 로그 | `%USERPROFILE%\SubTrans\log.txt` |

> `%USERPROFILE%` 은 보통 `C:\Users\내이름` 입니다. 파일 탐색기 주소창에 `%USERPROFILE%\SubTrans` 를 입력하면 바로 열립니다.

**설정 초기화**: 프로그램을 종료하고 `settings.json` 을 지운 뒤 다시 실행하세요.

**완전히 삭제하기**

1. 트레이 아이콘 우클릭 → **종료**
2. 프로그램 폴더 삭제
3. `%USERPROFILE%\SubTrans` 폴더 삭제 (실행 환경, 모델, 설정이 모두 지워집니다)

프로그램이 만드는 파일은 모두 `%USERPROFILE%\SubTrans` 안에 있으며, 레지스트리나 시작 프로그램에는 아무것도 등록하지 않습니다.

---

## 동작 방식과 참고 성능

```
PC 소리 (WASAPI 루프백) 또는 마이크
  → 16kHz 모노로 변환
  → 음량으로 말소리 / 무음 구분
  → 말하는 중:   작은 모델로 약 1초마다 미리보기 자막 (+ 미리보기 번역)       ← 파란 글씨
  → 문장 끝 (0.6초 무음):
        미리보기 결과를 바로 확정 자막으로 표시하고 번역 시작
        → 뒤에서 고른 모델로 다시 인식해 결과가 다르면 교체
  → 번역 (Google / DeepL / LLM, 앞 문장 문맥 포함) → 자막 창 + 자막 기록
```

**참고 성능** (개발자 PC에서 잰 값입니다. PC마다 다릅니다)

CPU만 사용 (Intel Core i5-14600K):

| 모델 | 1회 인식 시간 | 용도 |
|---|---|---|
| base | 약 0.8초 | 미리보기 |
| small | 약 2.5초 | 확정 자막 (기본) |
| medium / large-v3-turbo | CPU로는 느림 | GPU 권장 |

AMD Radeon RX 9060 XT (Vulkan), 실제 영상으로 측정:

| 설정 | 인식 중 자막 갱신 | 문장이 끝난 뒤 확정까지 | 정확도 |
|---|---|---|---|
| GPU + small | 약 1초마다 | 약 0.7초 | 좋음 (가끔 오타) |
| GPU + large-v3-turbo + 빠른 미리보기 | 약 1~1.3초마다 | 약 2~3초 | 가장 좋음 |
| (참고) CPU + small + 빠른 미리보기 | 약 1.3초마다 | 약 2.5~5초 | 좋음 |

---

## 개발자용 정보

**콘솔에서 직접 실행 (디버그 출력 보기)**

```powershell
$env:SUBTRANS_DEBUG = "1"
& "$env:USERPROFILE\SubTrans\venv\Scripts\python.exe" -m subtrans
```

(프로젝트 폴더에서 실행하세요. `run.bat` 은 콘솔 없이 `pythonw.exe` 로 실행하고 출력을 `log.txt` 에 남깁니다.)

| 환경 변수 | 설명 |
|---|---|
| `SUBTRANS_DEBUG=1` | 인식 시간, 사용 장치 등 디버그 정보 출력 |
| `SUBTRANS_HOME` | 설정·모델·로그 폴더 위치 변경 (기본 `%USERPROFILE%\SubTrans`). 실행 환경(venv) 위치는 `setup.bat` / `run.bat` 의 `VENV` 값입니다 |

**프로젝트 구조**

```
setup.bat          실행 환경 만들기 (%USERPROFILE%\SubTrans\venv) + 패키지 설치
run.bat            콘솔 창 없이 실행
requirements.txt   필요한 Python 패키지
subtrans/
  __main__.py      python -m subtrans 진입점
  app.py           프로그램 본체: 각 부분 연결, 트레이 메뉴, 단축키 처리
  audio.py         WASAPI 루프백 / 마이크 캡처, 16kHz 변환
  transcriber.py   스트리밍 음성 인식 (미리보기 + 확정, 환각 문구 필터, 장치 선택)
  whispercpp.py    AMD/Intel GPU용 whisper.cpp(Vulkan) 엔진 (ctypes 연결, 런타임 검증·다운로드)
  translator.py    Google / DeepL / LLM 번역, 순서를 지키는 번역 스레드
  overlay.py       항상 위 반투명 자막 창 (잠금, 전역 단축키, 도구 막대)
  settings_ui.py   설정 창
  history.py       자막 기록, TXT / SRT 저장
  config.py        설정값, 언어 목록, 저장 / 불러오기
docs/images/       README 스크린샷
```

---

## 사용한 오픈소스

이 프로그램은 다음 오픈소스 프로젝트 덕분에 만들 수 있었습니다.

| 프로젝트 | 용도 | 라이선스 |
|---|---|---|
| [OpenAI Whisper](https://github.com/openai/whisper) | 음성 인식 모델 | MIT |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) / [CTranslate2](https://github.com/OpenNMT/CTranslate2) | CPU · NVIDIA 음성 인식 엔진 | MIT |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | AMD · Intel GPU(Vulkan) 음성 인식 엔진 | MIT |
| [Whisper.net](https://github.com/sandrohanea/whisper.net) | whisper.cpp Vulkan 빌드 (런타임 패키지) | MIT |
| [Silero VAD](https://github.com/snakers4/silero-vad) | 음성 구간 감지 (faster-whisper에 포함) | MIT |
| [PySide6 (Qt for Python)](https://doc.qt.io/qtforpython/) | 화면(UI) | LGPL-3.0 |
| [PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch) | WASAPI 루프백 오디오 캡처 | MIT |
| [python-soxr](https://github.com/dofuuz/python-soxr) | 오디오 샘플레이트 변환 | LGPL-2.1+ |
| [NumPy](https://numpy.org/), [Requests](https://requests.readthedocs.io/), [huggingface_hub](https://github.com/huggingface/huggingface_hub) | 계산, 통신, 모델 다운로드 | BSD / Apache-2.0 |

---

## 면책 조항과 라이선스

- **Google 번역**은 공식 API가 아닌 무료 웹 주소를 사용합니다. Google이 공식 지원하는 방식이 아니므로
  예고 없이 막힐 수 있고, 대량·상업적 사용에는 적합하지 않습니다. 안정적으로 쓰려면 DeepL 이나 LLM API를 사용하세요.
- 음성 인식과 번역 결과에는 오류가 있을 수 있습니다. 중요한 내용은 원문으로 확인하세요.
- 이 프로젝트는 Google, DeepL, OpenAI, DeepSeek, NVIDIA, AMD, Intel 및 기타 상용 제품과 관련이 없으며, 각 상표는 해당 소유자의 것입니다.
- 번역 API 이용 요금과 이용 약관 준수는 사용자 책임입니다.

**라이선스**: 이 프로젝트의 코드는 [MIT 라이선스](LICENSE)로 공개합니다. 자유롭게 사용·수정·배포할 수 있으며, 배포할 때는 저작권 표시와 라이선스 문구를 함께 포함해 주세요.
함께 쓰는 오픈소스 라이브러리와 모델은 각자의 라이선스를 따릅니다([사용한 오픈소스](#사용한-오픈소스) 참고).
