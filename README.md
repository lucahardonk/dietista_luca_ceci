# Dietista Luca & Ceci

A self-hosted seasonal meal planner for two people with different calorie targets, served by a React web app and a Telegram bot that both read the same JSON file.

![Type: Personal project](https://img.shields.io/badge/Type-Personal%20project-blue)
![Status: In use](https://img.shields.io/badge/Status-In%20use-brightgreen)
![Category: Dev Ops](https://img.shields.io/badge/Category-Dev%20Ops-purple)
![React + Vite](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Telegram bot](https://img.shields.io/badge/Telegram-bot-26A5E4?logo=telegram&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

![Dietista poster: one JSON file, two interfaces, a seasonal meal planner for two](project_poster.png)

> Non-clinical draft: the plans must be validated by a dietitian.

## 📚 Contents

- [Project Description](#project-description)
- [How it works](#operation)
- [Technology and engineering decisions](#technology)
- [Project structure](#structure)
- [File guide](#files)
- [Installation and setup](#setup)
- [Project photos](#photos)
- [Authors and contributions](#authors)
- [Future work](#future)

<a id="project-description"></a>
## 🎯 Project Description

This project is about organising our lifestyle by eating healthier. It organises the weekly meals and groceries for **Luca (~2000 kcal)** and **Cecilia (~1600 kcal)**, so both of us can check today's plan and the shopping list from any device, without relying on a third-party service.

The peculiarity of the project is the deployment: everything runs in Docker on my **Proxmox server with fully redundant (mirrored) storage**.

<a id="operation"></a>
## ⚙️ How It Works

All the plans live in a single file, [`data/plans.json`](data/plans.json): profiles, menus per month / week A-B-C-D / day, shopping lists, seasonal produce, notes and recipes. Two interfaces read it:

**Web app** (React + Vite)

| Tab | What it shows |
| --- | --- |
| Menu | Profile, month, week A/B/C/D and day; 5 meals with grams and kcal |
| Insieme ("together") | Both profiles side by side, with the total quantities to cook |
| Spesa (shopping) | Shopping list with checkboxes saved in the browser |
| Ricette (recipes) | Searchable recipes from `note.ricette` |
| Note | Notes sent from the bot, seasonality, exclusions, warnings |

The **⬇ Scarica** button downloads a backup of the plan, and **⬆ Carica** replaces `plans.json` with an uploaded file (atomic write).

**Telegram bot** (no LLM, deterministic answers)
- Quick buttons always under the chat: today / tomorrow / the day after, single meals, kcal, the next 3 days, shopping lists for 1 day, 3 days or the week, notes, help.
- Free sentences recognised by keywords, e.g. *"cosa mangio stasera?"*, *"pranzo di domani ceci"*, *"spesa 5 giorni"*, *"nota: meno pane a colazione"*.
- Commands such as `/oggi`, `/cena domani`, `/kcal`, `/spesa_settimana`, `/note <testo>`, `/profilo luca|cecilia|entrambi`, `/help`.
- At every start it sends **"🟢 Bot online!"** with the full list of what it can do to each authorised user.

**Rules applied by both:** every date uses its own month and its own A/B/C/D week (rotation by Monday of the month: 1st Monday = A, then B, C, D); **Sunday is a free day** (no menu, no shopping); with both profiles the shopping list shows the total and the split, e.g. `(L 150 + C 100)`; time zone `Europe/Rome`.

<a id="technology"></a>
## 🛠️ Technology and Engineering Decisions

| Technology or component | Role in this build | What I personally did |
| --- | --- | --- |
| JSON file (`data/plans.json`) | Single source of truth | Designed the schema: profiles, monthly A/B/C/D plans, shopping, seasonality, notes, recipes |
| React + Vite | Web app on port 5173 (mapped to 7861 on the host) | Built the Menu, Insieme, Spesa, Ricette and Note tabs, plus download/upload |
| python-telegram-bot | Telegram interface | Wrote buttons, commands and keyword parsing for free sentences |
| `telegram_agent/dieta_core.py` | Plan logic (day/week calculation, kcal, shopping, notes) | Wrote it with the standard library only, so the bot and the MCP server share it |
| Docker Compose | Runs `webapp` + `telegram-agent` | Mounted the whole `./data` folder in both services, with log rotation |
| Proxmox (mirrored storage) | Always-on home hosting | Deployed the stack on my own server |
| MCP server + local LLM *(archived)* | Earlier AI-assistant version | Built 10 MCP tools and an LLM bot, then replaced them with the deterministic bot |

### 🔍 Engineering Spotlight: One JSON file, two writers

**Why I used it:** a database would be overkill for two people, and a plain JSON file can be edited by hand, versioned with git, or updated by an AI. The difficulty is that **two services write to it**: the bot appends notes and the web app's "Carica" replaces the whole file.

**Implementation:**
- Both writers save **atomically** (temporary file + rename), so a reader never sees a half-written file.
- Atomic rename doesn't work on a bind mount of a single file, so [`docker-compose.yml`](docker-compose.yml) mounts the **entire `./data` folder** in both containers (with `:Z` for SELinux on Fedora).
- The web app runs on the Vite dev server on purpose, so changes to `plans.json` (including notes from the bot) appear without rebuilding the image. See [DOCKER.md](DOCKER.md).

**Security choices:** the token lives only in `.env` (excluded from git and the images); the bot answers only whitelisted numeric user IDs in private chats; it uses polling, so no inbound port is open. The web app has no authentication and is meant for the LAN/VPN only.

<a id="structure"></a>
## 🔧 Project Structure

```
                 ┌──────────────────────────┐
  browser  ───▶  │ webapp  (React + Vite)   │ ──┐
  :7861          └──────────────────────────┘   │  read / write (atomic)
                 ┌──────────────────────────┐   ├──▶  data/plans.json
  Telegram ───▶  │ telegram_agent (no LLM)  │ ──┘    (single source of truth)
                 └──────────────────────────┘
  (optional, archived)  mcp_server/ · chat_cli/ · llm_archivio/  →  local LLM
```

<a id="files"></a>
## 📁 File Guide

| File or folder | Why open it? |
| --- | --- |
| [`data/plans.json`](data/plans.json) | The plans themselves: profiles, menus, shopping, seasonality, notes, recipes |
| [`webapp/`](webapp) | React web app ([webapp/README.md](webapp/README.md)) |
| [`telegram_agent/bot.py`](telegram_agent/bot.py) | Telegram bot: buttons, commands, keyword parsing |
| [`telegram_agent/dieta_core.py`](telegram_agent/dieta_core.py) | Shared plan logic (standard library only) |
| [`docker-compose.yml`](docker-compose.yml) | Starts `webapp` and `telegram-agent` |
| [`DOCKER.md`](DOCKER.md) | Detailed Docker guide and Telegram security checklist (Italian) |
| [`.env.example`](.env.example) | Bot variables to copy into `.env` |
| [`mcp_server/`](mcp_server), [`chat_cli/`](chat_cli), [`llm_archivio/`](llm_archivio) | Archived LLM/MCP version, kept for future reuse |
| `media/` | Screenshot used in this README |
| `project_poster.png` | Project poster |

<a id="setup"></a>
## 🚀 Installation and Setup

**Requirements:** Docker with the compose plugin (tested on Fedora), a Telegram bot token from @BotFather and the numeric user IDs of the allowed users (from @userinfobot).

1. **Prepare:**
   ```bash
   git clone https://github.com/lucahardonk/dietista_luca_ceci.git
   cd dietista_luca_ceci
   cp .env.example .env
   ```
2. **Configure:** fill in `.env`:

   | Variable | Required | Example |
   | --- | --- | --- |
   | `TELEGRAM_TOKEN` | yes | `123456:ABC...` |
   | `ALLOWED_CHAT_IDS` | yes | `111111111,222222222` |
   | `CHAT_PROFILI` | no | `111111111:luca,222222222:cecilia` |

3. **Run:**
   ```bash
   docker compose up -d --build
   docker compose logs -f telegram-agent
   ```
4. **Verify:** open `http://<server-ip>:7861` for the web app; each authorised user receives **"🟢 Bot online!"** (only if they have pressed **Start** on the bot at least once).

**Updating the server:** back up `data/plans.json` first (it contains the notes), then `git pull origin main` and `docker compose up -d --build`. After editing `.env`, use `docker compose up -d`: a plain `restart` doesn't re-read it.

<a id="photos"></a>
## 🖼️ Project Photos

![Web app Menu tab showing Luca's Monday meals with grams and kcal](media/webapp_menu.png)

*The Menu tab: profile selector (Luca 2000 kcal / Cecilia 1600 kcal), month, week A/B/C/D and day, then the five meals with grams and kcal for each food.*

<a id="authors"></a>
## 👤 Authors and Contributions

- **Luca Hardonk** designed the data model, wrote the web app and the Telegram bot, and deployed the stack on his Proxmox server.
- **Cecilia** is the second user of the plan (the "Ceci" profile).

<a id="future"></a>
## 🔭 Future Work

- **What I'd add:** authentication on the web app, so it can be reached safely from outside the LAN without a VPN.
- **What I'd do differently:** "Carica" replaces the whole file, notes included, so a careless upload can lose them. Merging an upload with the existing notes, or keeping automatic backups, would remove that risk.

See [LICENSE](LICENSE).
