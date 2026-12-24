# Makefile 与部署自动化：从入门到精通

> 一本围绕 `Makefile` 展开的完整学习书籍。书中以本项目根目录的 `Makefile` 为切入点，系统讲解 `Make` 工具本身、与 `Docker`、`Docker Compose`、CI/CD、云服务器、NAS 等部署场景的自动化实践，以及自动化脚本编写的最佳实践。

---

# 前言：为什么 Make 至今仍是开发入口

`Make` 诞生于 1976 年，最初是为了解决 C/C++ 项目中源码编译依赖问题。然而，四十多年后的今天，它仍然活跃在前端、后端、数据科学、DevOps 等各个领域。原因非常简单：

- 几乎每个开发者都会使用命令行；
- 几乎每个项目都需要一组标准化的命令入口；
- 几乎每个团队都厌恶“我本地可以这样跑，你怎么不行”的问题。

`Makefile` 就是项目的“命令说明书 + 自动化入口”。它用一段简短、可版本控制、可共享的文本，把复杂的开发流程抽象成 `make dev`、`make test`、`make build`、`make deploy` 等统一命令。

本书以一个真实项目的 `Makefile` 为起点：

```makefile
.PHONY: dev-api dev-web up down

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

up:
	docker compose up --build -d

down:
	docker compose down
```

然后逐步展开，直到你能独立写出生产级的 Makefile、Dockerfile、Docker Compose 编排文件，并能把一个全栈项目稳定地部署到云服务器或 NAS。

---

# 第一部分：Makefile 基础

## 第 1 章：Make 是什么

### 1.1 Make 的核心思想

`Make` 的核心思想是：**用规则（Rule）描述“目标（Target）—依赖（Prerequisite）—命令（Command）”的关系。**

当你执行 `make target` 时，Make 会做三件事：

1. 检查 `target` 是否存在；
2. 如果不存在，或者依赖文件比目标文件更新，则执行命令生成目标；
3. 如果目标已经是最新的，则跳过。

因此，Make 最初被设计为“构建工具”，它通过文件时间戳来决定是否需要重新构建。现代项目中的 Makefile 通常使用 `.PHONY` 目标，因为目标不对应实际文件，而是对应一个动作。

### 1.2 安装与版本

- Linux：通常自带 GNU Make，命令 `make --version`。
- macOS：自带 GNU Make（较旧），建议通过 `brew install make` 安装最新版，使用 `gmake`。
- Windows：推荐安装 MSYS2、Git Bash 或 WSL，使用 `make` 命令。

### 1.3 第一个 Makefile

```makefile
hello:
	echo "Hello, Make!"
```

执行：

```bash
make hello
```

注意：**命令前必须是 Tab 字符，不能是空格**。这是 Makefile 最常见的初学者错误。

### 1.4 推荐书目

- 《GNU Make 项目管理（第 3 版）》（Robert Mecklenburg）—— 经典，必读。
- GNU Make 官方手册：https://www.gnu.org/software/make/manual/make.html

---

## 第 2 章：基本语法与结构

### 2.1 规则的三要素

```makefile
target: prerequisites
	command1
	command2
```

- `target`：目标，可以是文件名或动作名。
- `prerequisites`：依赖，一个或多个文件或目标。
- `command`：生成目标所需执行的 Shell 命令，必须以 Tab 开头。

### 2.2 目标文件 vs 伪目标

**目标文件**：

```makefile
app: main.o utils.o
	gcc -o app main.o utils.o

main.o: main.c
	gcc -c main.c -o main.o

utils.o: utils.c
	gcc -c utils.c -o utils.o
```

**伪目标**：

```makefile
.PHONY: clean
clean:
	rm -f app main.o utils.o
```

`.PHONY` 告诉 Make：这个目标不生成文件，每次执行都重新运行命令。现代项目中的 `dev`、`test`、`build`、`deploy` 几乎都是伪目标。

### 2.3 多规则共享目标

```makefile
all: build test

build:
	@echo "Building..."

test:
	@echo "Testing..."
```

执行 `make all` 会先执行 `build`，再执行 `test`。

### 2.4 动手练习

1. 创建一个 `Makefile`，包含 `build`、`test`、`clean` 三个伪目标。
2. 执行 `make`（默认执行第一个目标）和 `make all`。
3. 故意把命令前的 Tab 换成空格，观察报错。

---

## 第 3 章：变量与自动变量

### 3.1 自定义变量

Makefile 中的变量有两种赋值方式：

| 方式 | 含义 | 示例 |
|------|------|------|
| `=` | 递归展开（使用时才求值） | `FOO = $(BAR)` |
| `:=` | 简单展开（定义时立即求值） | `FOO := $(BAR)` |
| `?=` | 若未定义则赋值 | `FOO ?= default` |
| `+=` | 追加 | `FOO += more` |

```makefile
NAME := MyProject
VERSION := 1.0.0

build:
	@echo "Building $(NAME) v$(VERSION)"
```

### 3.2 环境变量与命令行覆盖

命令行传值优先级最高：

```bash
make build VERSION=2.0.0
```

环境变量也可以在 Makefile 中读取：

```makefile
USER := $(shell whoami)
```

### 3.3 自动变量

自动变量只在规则命令中有效：

| 变量 | 含义 |
|------|------|
| `$@` | 当前目标名 |
| `$<` | 第一个依赖 |
| `$^` | 所有依赖（去重） |
| `$+` | 所有依赖（保留重复） |
| `$?` | 比目标更新的依赖 |
| `$(@D)` | 目标目录部分 |
| `$(@F)` | 目标文件名部分 |

示例：

```makefile
%.o: %.c
	gcc -c $< -o $@
```

### 3.4 推荐书目

- 《GNU Make 项目管理》第 3-5 章
- GNU Make 官方手册第 6 章：How to Use Variables

### 3.5 动手练习

1. 用 `$(shell ...)` 获取当前 Git 分支名，并打印在 `make info` 中。
2. 把 `docker compose up --build -d` 抽象成变量 `DOCKER_UP`，然后在多个目标中复用。

---

## 第 4 章：条件判断与函数

### 4.1 条件判断

```makefile
ifeq ($(OS),Windows_NT)
	SHELL := cmd.exe
else
	SHELL := /bin/bash
endif
```

常用条件：

- `ifeq` / `ifneq`：字符串相等/不相等
- `ifdef` / `ifndef`：变量是否定义

### 4.2 内置函数

Make 提供大量文本处理函数：

```makefile
FILES := main.c utils.c

# 替换后缀
OBJS := $(patsubst %.c,%.o,$(FILES))
# 结果：main.o utils.o

# 获取目录
DIR := $(dir $(FILES))

# 获取文件名
BASE := $(notdir $(FILES))

# 字符串替换
NAME := $(subst foo,bar,$(NAME))
```

### 4.3 自定义函数与 `call`

```makefile
define run_in_dir
	cd $(1) && $(2)
endef

backend-dev:
	$(call run_in_dir,backend,uvicorn app.main:app --reload)
```

### 4.4 推荐书目

- GNU Make 官方手册第 8 章：Functions for Transforming Text

### 4.5 动手练习

1. 写一个 `Makefile`，根据 `$(OS)` 变量自动选择 `docker` 或 `docker.exe`。
2. 用 `patsubst` 把 `src/a.c src/b.c` 转换成 `dist/a.o dist/b.o`。

---

## 第 5 章：模式规则与隐式规则

### 5.1 模式规则

模式规则用 `%` 通配文件名：

```makefile
%.o: %.c
	gcc -c $< -o $@

main: main.o utils.o
	gcc -o $@ $^
```

### 5.2 隐式规则

GNU Make 内置了大量隐式规则，例如：

```makefile
main: main.o utils.o
```

即使不写 `%.o: %.c`，Make 也会自动调用 `cc -c` 编译 `.c` 文件。但在现代项目中，建议显式定义规则，避免不可控行为。

### 5.3 静态模式规则

```makefile
objects := main.o utils.o

$(objects): %.o: %.c
	gcc -c $< -o $@
```

静态模式规则比 `%` 更精确，只对 `$(objects)` 列表中的文件生效。

### 5.4 动手练习

1. 用静态模式规则编译一个 C 项目。
2. 对比普通模式规则与静态模式规则的行为差异。

---

# 第二部分：Makefile 进阶

## 第 6 章：伪目标 `.PHONY` 的完整理解

### 6.1 为什么需要 `.PHONY`

如果项目里有一个真实文件叫 `clean`，且没有 `.PHONY`，那么 `make clean` 会检查 `clean` 文件是否存在，如果存在且最新，就不会执行命令。这显然不是我们希望的行为。

```makefile
.PHONY: clean build test deploy
```

### 6.2 `.PHONY` 与依赖组合

```makefile
.PHONY: all build test deploy

all: build test deploy

build:
	npm run build

test:
	npm run test

deploy:
	scp -r dist/ server:/var/www/
```

执行 `make all` 会依次完成构建、测试、部署。

### 6.3 推荐书目

- 《GNU Make 项目管理》第 2 章

---

## 第 7 章：并行构建与任务调度

### 7.1 `make -j` 并行执行

```bash
make -j4
```

表示最多同时运行 4 个任务。对于独立的目标（如多模块构建），可以显著提速。

### 7.2 依赖顺序与并行冲突

如果两个任务依赖同一个文件，Make 会按依赖顺序执行。但并行时需要注意共享资源冲突，例如多个任务同时写入同一个文件。

```makefile
.PHONY: all build-frontend build-backend

all: build-frontend build-backend

build-frontend:
	cd frontend && npm run build

build-backend:
	cd backend && docker build -t api .
```

这两个目标互相独立，可以安全并行：

```bash
make -j2 all
```

### 7.3 动手练习

1. 写一个包含 3 个独立 `build-*` 目标的 Makefile，用 `time make -j1` 和 `time make -j3` 对比耗时。

---

## 第 8 章：递归 Make 与大型项目

### 8.1 子目录 Makefile

大型项目常常在子目录中也有 Makefile：

```makefile
# 根目录 Makefile
.PHONY: all

all:
	$(MAKE) -C backend
	$(MAKE) -C frontend
```

`$(MAKE)` 会保留当前 Make 的上下文（如 `-j` 参数）。

### 8.2 传递变量

```makefile
backend:
	$(MAKE) -C backend BUILD_TYPE=production
```

### 8.3 递归 Make 的优缺点

**优点**：结构清晰，子项目独立。
**缺点**：依赖关系跨越目录时变得复杂，调试困难。

### 8.4 推荐书目

- 《GNU Make 项目管理》第 6 章：Large Projects

---

## 第 9 章：Makefile 调试与排错

### 9.1 常用调试技巧

```bash
# 只打印命令，不执行
make -n target

# 打印调试信息
make -d target

# 忽略错误继续执行
make -k target

# 打印变量值
make -p | grep VARIABLE
```

### 9.2 在 Makefile 中打印调试信息

```makefile
$(info Building in $(PWD))
$(warning This is a warning)
$(error This stops the build)
```

### 9.3 常见错误

- **missing separator**：命令前不是 Tab。
- **No rule to make target**：目标依赖的文件不存在，且没有规则生成它。
- **command not found**：命令路径问题或环境变量未设置。

### 9.4 动手练习

1. 故意写一个命令前为空格的 Makefile，运行 `make` 查看错误。
2. 使用 `make -n` 预览 `make up` 会执行哪些命令。

---

# 第三部分：Makefile 与项目实战

## 第 10 章：全栈项目 Makefile 设计

### 10.1 分层设计思路

一个好的全栈项目 Makefile 应该分层：

- 环境准备层：`make install`、`make venv`、`make deps`
- 开发层：`make dev`、`make dev-api`、`make dev-web`
- 测试层：`make test`、`make lint`、`make type-check`
- 构建层：`make build`
- 部署层：`make up`、`make down`、`make deploy`

### 10.2 本项目 Makefile 演进

初始版本：

```makefile
.PHONY: dev-api dev-web up down

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

up:
	docker compose up --build -d

down:
	docker compose down
```

### 10.3 生产级 Makefile 示例

```makefile
# 变量定义
BACKEND_DIR := backend
FRONTEND_DIR := frontend
VENV := $(BACKEND_DIR)/.venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
UVICORN := $(VENV)/bin/uvicorn
NPM := npm
DOCKER_COMPOSE := docker compose

# 默认目标
.PHONY: all
all: help

# 帮助信息
.PHONY: help
help:
	@echo "Available targets:"
	@echo "  make install       - 安装所有依赖"
	@echo "  make dev-api       - 启动后端开发服务器"
	@echo "  make dev-web       - 启动前端开发服务器"
	@echo "  make dev           - 同时启动前后端（需 tmux/screen）"
	@echo "  make test          - 运行测试"
	@echo "  make lint          - 代码检查"
	@echo "  make build         - 生产构建"
	@echo "  make up            - Docker Compose 启动"
	@echo "  make down          - Docker Compose 停止"
	@echo "  make logs          - 查看 Docker 日志"
	@echo "  make deploy        - 部署到远程服务器"

# 环境准备
.PHONY: install
install: venv frontend-deps

.PHONY: venv
venv: $(VENV)/bin/activate

$(VENV)/bin/activate:
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r $(BACKEND_DIR)/requirements.txt

.PHONY: frontend-deps
frontend-deps:
	cd $(FRONTEND_DIR) && $(NPM) ci

# 开发
.PHONY: dev-api
dev-api:
	$(UVICORN) $(BACKEND_DIR)/app.main:app --reload --port 8000

.PHONY: dev-web
dev-web:
	cd $(FRONTEND_DIR) && $(NPM) run dev

# 测试
.PHONY: test
test: test-backend test-frontend

.PHONY: test-backend
test-backend:
	cd $(BACKEND_DIR) && $(PYTHON) -m pytest

.PHONY: test-frontend
test-frontend:
	cd $(FRONTEND_DIR) && $(NPM) run test

# 构建
.PHONY: build
build:
	cd $(FRONTEND_DIR) && $(NPM) run build
	cd $(BACKEND_DIR) && docker build -t a-share-api .

# 部署
.PHONY: up
up:
	$(DOCKER_COMPOSE) up --build -d

.PHONY: down
down:
	$(DOCKER_COMPOSE) down

.PHONY: logs
logs:
	$(DOCKER_COMPOSE) logs -f

.PHONY: deploy
deploy: build
	scp -r $(FRONTEND_DIR)/dist user@server:/var/www/
	ssh user@server "cd /opt/app && docker compose up -d"
```

### 10.4 动手练习

1. 为本项目 Makefile 增加 `install`、`test`、`lint`、`logs` 目标。
2. 为 `help` 目标添加自动生成功能（从 Makefile 注释中提取目标说明）。

---

## 第 11 章：环境变量与配置管理

### 11.1 使用 `.env` 文件

```makefile
include .env
export
```

`.env` 内容：

```
APP_PORT=8080
DATABASE_PATH=/app/data/a_share_signal.db
MARKET_REFRESH_SECONDS=90
```

### 11.2 多环境配置

```makefile
ENV ?= development

ifeq ($(ENV),production)
	COMPOSE_FILE := docker-compose.yml:docker-compose.prod.yml
else
	COMPOSE_FILE := docker-compose.yml:docker-compose.override.yml
endif

up:
	COMPOSE_FILE=$(COMPOSE_FILE) docker compose -f $(COMPOSE_FILE) up -d
```

### 11.3 敏感信息管理

永远不要将密码、密钥直接写入 Makefile。使用环境变量或密钥管理工具：

```makefile
deploy:
	ssh -i $(SSH_KEY) user@server "docker login -u $(REGISTRY_USER) -p $(REGISTRY_PASS)"
```

---

## 第 12 章：Makefile 与脚本语言集成

### 12.1 与 Shell 脚本结合

```makefile
.PHONY: migrate
migrate:
	@bash scripts/migrate.sh
```

### 12.2 与 Python 脚本结合

```makefile
.PHONY: seed
seed:
	$(PYTHON) scripts/seed_data.py
```

### 12.3 什么时候用 Makefile，什么时候用脚本

- 简单命令组合：Makefile
- 复杂逻辑、循环、条件：Shell/Python 脚本
- 长流程、错误处理、日志：专用脚本，由 Makefile 调用

---

# 第四部分：Docker 与容器化部署

## 第 13 章：Docker 基础概念

### 13.1 容器 vs 虚拟机

容器共享宿主机内核，启动快、资源占用少。虚拟机运行完整操作系统，隔离性更强。

### 13.2 核心概念

- **镜像（Image）**：只读模板，包含应用及运行环境。
- **容器（Container）**：镜像的运行实例。
- **Dockerfile**：定义镜像构建步骤的文本文件。
- **卷（Volume）**：持久化存储，独立于容器生命周期。
- **网络（Network）**：容器间通信的虚拟网络。

### 13.3 常用命令

```bash
docker build -t myapp .
docker run -d -p 8080:80 myapp
docker ps
docker logs container_id
docker exec -it container_id sh
docker stop container_id
docker rm container_id
```

### 13.4 推荐书目

- 《Docker 技术入门与实战》
- Docker 官方文档：https://docs.docker.com

---

## 第 14 章：Dockerfile 详解

### 14.1 本项目后端 Dockerfile

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN mkdir -p /app/data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

逐行解释：

- `FROM python:3.12-slim`：基于 Python 3.12 精简版镜像。
- `ENV PYTHONDONTWRITEBYTECODE=1`：不生成 `.pyc` 文件。
- `ENV PYTHONUNBUFFERED=1`：Python 输出直接到标准输出，不缓冲。
- `WORKDIR /app`：设置工作目录。
- `COPY requirements.txt .`：先复制依赖文件，利用 Docker 缓存层。
- `RUN pip install`：安装依赖。
- `COPY app ./app`：再复制源码，源码变更时不会重新安装依赖。
- `RUN mkdir -p /app/data`：创建数据目录。
- `EXPOSE 8000`：声明端口。
- `CMD [...]`：容器启动时执行的命令。

### 14.2 本项目前端 Dockerfile

```dockerfile
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json .
RUN npm install
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
```

这是**多阶段构建**：

1. 第一阶段用 Node 镜像构建前端静态文件。
2. 第二阶段只取 Nginx 镜像和构建产物，最终镜像极小。

### 14.3 Dockerfile 优化原则

1. **利用缓存**：把不常变化的指令放在前面（如依赖安装），常变化的放在后面（如源码复制）。
2. **镜像最小化**：使用 `-slim` 或 `-alpine` 基础镜像，多阶段构建。
3. **非 root 运行**：生产环境应创建非 root 用户。
4. **清理临时文件**：使用 `--no-cache-dir`、合并 RUN 指令。

### 14.4 推荐书目

- 《Docker 进阶与实战》
- Dockerfile 最佳实践：https://docs.docker.com/develop/develop-images/dockerfile_best-practices/

### 14.5 动手练习

1. 为 `backend/Dockerfile` 增加非 root 用户运行。
2. 用 `docker history` 查看镜像每一层大小，优化最大层。

---

## 第 15 章：Docker Compose 编排

### 15.1 什么是 Docker Compose

Docker Compose 用于定义和运行多容器应用。通过一个 `docker-compose.yml` 文件，可以一次性启动、停止、管理多个服务。

### 15.2 本项目 docker-compose.yml 解析

```yaml
services:
  api:
    build: ./backend
    environment:
      DATABASE_PATH: /app/data/a_share_signal.db
      MARKET_REFRESH_SECONDS: ${MARKET_REFRESH_SECONDS:-90}
      CORS_ORIGINS: http://localhost:8080
    volumes:
      - market_data:/app/data
    restart: unless-stopped

  web:
    build: ./frontend
    ports:
      - "${APP_PORT:-8080}:80"
    depends_on:
      - api
    restart: unless-stopped

volumes:
  market_data:
```

解析：

- `services:`：定义服务。
- `api` / `web`：两个服务名，也是 Docker 网络中的 DNS 主机名。
- `build: ./backend`：从指定目录的 Dockerfile 构建镜像。
- `environment`：环境变量，支持 `${VAR:-default}` 默认值语法。
- `volumes`：挂载命名卷，数据持久化。
- `ports`：端口映射，宿主机 `8080` → 容器 `80`。
- `depends_on`：声明启动顺序，但不做健康检查等待。
- `restart: unless-stopped`：除非手动停止，否则自动重启。

### 15.3 常用 Docker Compose 命令

```bash
# 启动（后台）
docker compose up -d

# 启动并重新构建镜像
docker compose up --build -d

# 停止并删除容器
docker compose down

# 停止并删除容器 + 卷（数据清空）
docker compose down -v

# 查看日志
docker compose logs -f

# 查看某个服务日志
docker compose logs -f api

# 进入容器
docker compose exec api sh

# 重启服务
docker compose restart api

# 拉取最新镜像（若使用 image 而非 build）
docker compose pull
```

### 15.4 推荐书目

- Docker Compose 官方文档：https://docs.docker.com/compose/

---

## 第 16 章：多阶段构建与镜像优化

### 16.1 为什么要多阶段构建

构建前端需要 Node 工具链，但运行时只需要 Nginx 和静态文件。多阶段构建可以把最终镜像从几百 MB 降到几十 MB。

### 16.2 镜像层缓存

Docker 镜像由多层组成，每层对应 Dockerfile 中的一条指令。如果某层依赖没有变化，Docker 会直接使用缓存。

优化技巧：

```dockerfile
# 先复制依赖文件，安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再复制源码
COPY app ./app
```

这样修改源码后不会重新安装依赖。

### 16.3 镜像体积优化

1. 使用 `python:3.12-slim` 而非 `python:3.12`。
2. 使用 `node:20-alpine` 而非 `node:20`。
3. 多阶段构建。
4. 清理缓存：`rm -rf /var/cache/apt/*` 等。

### 16.4 动手练习

1. 构建镜像后执行 `docker images`，对比 `python:3.12` 和 `python:3.12-slim` 的大小差异。
2. 为本项目前端镜像添加 `RUN npm cache clean --force` 优化。

---

# 第五部分：部署自动化

## 第 17 章：本地开发与生产环境

### 17.1 环境差异

| 维度 | 本地开发 | 生产环境 |
|------|----------|----------|
| 后端 | `uvicorn --reload` | 多 worker、无热重载 |
| 前端 | Vite 开发服务器 | Nginx 静态文件 |
| 数据库 | 本地 SQLite | Docker 卷持久化 |
| 端口 | 8000 / 5173 | 80 / 443 |
| 日志 | 控制台输出 | 文件/日志系统 |

### 17.2 环境变量管理

```makefile
# 默认开发环境
ENV ?= dev

ifeq ($(ENV),prod)
	UVICORN_WORKERS := 4
	COMPOSE_FILE := docker-compose.yml:docker-compose.prod.yml
else
	UVICORN_WORKERS := 1
	COMPOSE_FILE := docker-compose.yml
endif

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000 --workers $(UVICORN_WORKERS)

up:
	docker compose -f $(COMPOSE_FILE) up -d
```

---

## 第 18 章：CI/CD 与 Makefile

### 18.1 什么是 CI/CD

- **CI（Continuous Integration）**：持续集成，代码提交后自动构建、测试。
- **CD（Continuous Deployment）**：持续部署，测试通过后自动部署。

### 18.2 Makefile 在 CI 中的角色

```yaml
# .github/workflows/ci.yml 示例
name: CI
on: [push]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Install dependencies
        run: make install
      - name: Run tests
        run: make test
      - name: Build Docker images
        run: make build
```

### 18.3 GitHub Actions 示例

```yaml
name: Deploy
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build and push images
        run: |
          docker build -t registry/api:latest backend/
          docker build -t registry/web:latest frontend/
          docker push registry/api:latest
          docker push registry/web:latest
      - name: Deploy to server
        run: |
          ssh user@server "cd /opt/app && docker compose pull && docker compose up -d"
```

### 18.4 推荐书目

- 《GitHub Actions 实战》
- GitHub Actions 官方文档：https://docs.github.com/actions

---

## 第 19 章：部署到云服务器

### 19.1 云服务器部署流程

1. 购买云服务器（阿里云、腾讯云、AWS、Azure 等）。
2. 安装 Docker 和 Docker Compose。
3. 上传项目代码或拉取镜像。
4. 配置域名、HTTPS、防火墙。
5. 启动服务：`make up`。

### 19.2 使用 Makefile 简化部署

```makefile
REMOTE_HOST := user@server-ip
REMOTE_DIR := /opt/a-share-signal-lab
SSH_KEY := ~/.ssh/id_rsa

.PHONY: deploy
deploy:
	ssh -i $(SSH_KEY) $(REMOTE_HOST) "mkdir -p $(REMOTE_DIR)"
	scp -i $(SSH_KEY) -r docker-compose.yml backend frontend nginx.conf $(REMOTE_HOST):$(REMOTE_DIR)/
	ssh -i $(SSH_KEY) $(REMOTE_HOST) "cd $(REMOTE_DIR) && docker compose pull && docker compose up -d"
```

### 19.3 使用镜像仓库部署

更优雅的做法是构建镜像后推送到镜像仓库，服务器只拉取镜像：

```makefile
REGISTRY := registry.cn-hangzhou.aliyuncs.com/myname

.PHONY: build-pushuild-push:
	docker build -t $(REGISTRY)/api:latest backend/
	docker build -t $(REGISTRY)/web:latest frontend/
	docker push $(REGISTRY)/api:latest
	docker push $(REGISTRY)/web:latest

.PHONY: deploy
deploy: build-push
	ssh $(REMOTE_HOST) "cd $(REMOTE_DIR) && docker compose pull && docker compose up -d"
```

### 19.4 推荐书目

- 《Linux 服务器运维实战》
- 《Nginx 高性能 Web 服务器详解》

---

## 第 20 章：部署到 NAS（绿联云）

### 20.1 为什么选 NAS 部署

- 24 小时在线，功耗低。
- 家庭/办公室局域网即可访问。
- 数据存储在自己设备上，隐私可控。

### 20.2 绿联云 NAS 部署方案

绿联 UGOS 系统通常基于 Linux，支持 Docker/Container Manager。有三种部署方式：

#### 方案 A：Docker Compose（推荐，需 SSH）

```bash
# 把项目传到 NAS
scp -r a-share-signal-lab root@nas-ip:/volume1/docker/

# 在 NAS 上执行
ssh root@nas-ip "cd /volume1/docker/a-share-signal-lab && docker compose up --build -d"
```

#### 方案 B：先构建镜像再导入

在 Mac/PC 上：

```bash
cd a-share-signal-lab
docker compose build
docker save a-share-signal-lab-api a-share-signal-lab-web -o images.tar
scp images.tar root@nas-ip:/volume1/docker/
```

在 NAS 上：

```bash
ssh root@nas-ip "docker load -i /volume1/docker/images.tar"
```

然后在绿联 Container Manager 中手动创建容器，或使用 SSH 执行 `docker compose up -d`。

#### 方案 C：纯 Container Manager 图形界面

1. 在 Mac/PC 上构建并导出镜像 tar。
2. 上传到 NAS 共享文件夹。
3. 打开 Container Manager → 镜像 → 导入镜像。
4. 创建 `api` 容器：不暴露端口，挂载数据卷到 `/app/data`，设置环境变量。
5. 创建 `web` 容器：映射 NAS 端口 `8080` → 容器 `80`，与 `api` 同一网络。
6. 先启动 `api`，再启动 `web`。

### 20.3 注意事项

- **架构兼容**：ARM 机型需使用 `--platform linux/arm64` 构建镜像，或使用支持多架构的基础镜像。
- **内存**：`akshare` + `scikit-learn` 较吃内存，建议 4GB 以上。
- **持久化**：`/app/data` 必须挂载到 NAS 本地目录，否则容器重启数据丢失。
- **时区**：添加 `TZ=Asia/Shanghai` 环境变量，确保交易时间正确。
- **网络**：`api` 和 `web` 必须在同一 Docker 网络，Nginx 才能通过 `http://api:8000` 访问后端。

### 20.4 Makefile 优化版（适合 NAS）

```makefile
.PHONY: nas-build nas-push nas-deploy

NAS_HOST := root@nas-ip
NAS_DIR := /volume1/docker/a-share-signal-lab

nas-build:
	docker compose build

nas-export: nas-build
	docker save a-share-signal-lab-api a-share-signal-lab-web -o images.tar

nas-push: nas-export
	scp images.tar $(NAS_HOST):$(NAS_DIR)/

nas-deploy: nas-push
	ssh $(NAS_HOST) "cd $(NAS_DIR) && docker load -i images.tar && docker compose up -d"
```

执行：

```bash
make nas-deploy
```

---

## 第 21 章：滚动更新与回滚

### 21.1 滚动更新

Docker Compose 本身没有 Kubernetes 那样复杂的滚动更新，但可以通过以下方式实现零停机：

```bash
# 拉取新镜像
docker compose pull

# 重新创建容器
docker compose up -d --no-deps --build web
```

### 21.2 回滚

```bash
# 回退到上一个镜像版本
docker compose down
docker image tag myapp:previous myapp:latest
docker compose up -d
```

### 21.3 使用 Makefile 封装

```makefile
.PHONY: update rollback

update:
	docker compose pull
	docker compose up -d

rollback:
	docker compose down
	docker image tag $(APP_IMAGE):previous $(APP_IMAGE):latest
	docker compose up -d
```

---

# 第六部分：高级主题与最佳实践

## 第 22 章：Makefile 与 Shell 脚本的最佳分工

### 22.1 原则

- **Makefile 负责命令编排**：定义入口、组合任务。
- **Shell/Python 脚本负责复杂逻辑**：循环、条件、错误处理、日志。

### 22.2 示例

```makefile
.PHONY: backupackup:
	@bash scripts/backup.sh
```

`scripts/backup.sh`：

```bash
#!/bin/bash
set -euo pipefail
DATE=$(date +%Y%m%d)
docker compose cp api:/app/data/a_share_signal.db ./backup/a_share_signal_${DATE}.db
echo "Backup completed: ./backup/a_share_signal_${DATE}.db"
```

---

## 第 23 章：跨平台 Makefile

### 23.1 平台差异

- Windows 使用 `cmd.exe` 或 PowerShell。
- macOS/Linux 使用 Bash/Zsh。
- 路径分隔符、命令差异（如 `rm` vs `del`）。

### 23.2 解决方案

1. 使用 `.ONESHELL:` 统一 Shell。
2. 使用 `$(OS)` 变量判断平台。
3. 使用 Git Bash / WSL 在 Windows 上运行 Makefile。
4. 在 Makefile 中显式设置 `SHELL`。

```makefile
ifeq ($(OS),Windows_NT)
	SHELL := powershell.exe
	.SHELLFLAGS := -Command
	RM := Remove-Item -Recurse -Force
else
	SHELL := /bin/bash
	RM := rm -rf
endif

clean:
	$(RM) dist
```

---

## 第 24 章：Makefile 生成器与现代化工具

### 24.1 任务运行器 alternatives

- **Just**：`justfile`，语法更现代，错误提示更好。
- **Mage**：Go 语言编写任务，跨平台一致。
- **Taskfile**：YAML 配置，适合团队共享。
- **npm scripts**：纯前端项目常用。
- **Poetry scripts / PDM scripts**：Python 项目常用。

### 24.2 什么时候不用 Make

- 项目完全在 Windows 上，且成员不熟悉命令行。
- 需要复杂的跨平台路径处理。
- 需要依赖图自动推导（如 Go 的 `go build` 自带）。

---

## 第 25 章：监控、日志与健康检查

### 25.1 健康检查

```dockerfile
HEALTHCHECK --interval=60s --timeout=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"
```

### 25.2 日志管理

```makefile
.PHONY: logs api-logs web-logs

logs:
	docker compose logs -f

api-logs:
	docker compose logs -f api

web-logs:
	docker compose logs -f web
```

### 25.3 资源监控

```bash
# 查看容器资源占用
docker stats

# 查看卷占用
docker system df -v
```

---

## 第 26 章：安全与权限

### 26.1 容器非 root 运行

```dockerfile
RUN groupadd -r appuser && useradd -r -g appuser appuser
USER appuser
```

### 26.2 敏感信息处理

- 不将密码写入 Makefile 或 Dockerfile。
- 使用 Docker Secrets、环境变量注入或密钥管理工具。

```makefile
deploy:
	ssh $(REMOTE_HOST) "docker login -u $(DOCKER_USER) -p $(DOCKER_PASS)"
```

其中 `DOCKER_USER` 和 `DOCKER_PASS` 在 CI 环境中设置，而不是本地 `.env`。

---

## 第 27 章：完整 Makefile 示例

以下是一个生产级 Makefile 模板，可直接参考：

```makefile
# ============================================================
# 项目配置
# ============================================================
PROJECT_NAME := a-share-signal-lab
BACKEND_DIR := backend
FRONTEND_DIR := frontend
PYTHON := $(BACKEND_DIR)/.venv/bin/python
PIP := $(BACKEND_DIR)/.venv/bin/pip
UVICORN := $(BACKEND_DIR)/.venv/bin/uvicorn
NPM := npm
DOCKER_COMPOSE := docker compose

# ============================================================
# 默认目标：显示帮助
# ============================================================
.PHONY: all
all: help

.PHONY: help
help:
	@echo "$(PROJECT_NAME) 可用命令："
	@echo "  make install         安装前后端依赖"
	@echo "  make dev-api         启动后端开发服务器"
	@echo "  make dev-web         启动前端开发服务器"
	@echo "  make dev             同时启动前后端（需手动开两个终端）"
	@echo "  make test            运行测试"
	@echo "  make lint            代码检查"
	@echo "  make build           构建前端与 Docker 镜像"
	@echo "  make up              Docker Compose 启动"
	@echo "  make down            Docker Compose 停止"
	@echo "  make logs            查看 Docker 日志"
	@echo "  make clean           清理构建产物"
	@echo "  make deploy          部署到远程服务器"
	@echo "  make nas-deploy      部署到绿联 NAS"

# ============================================================
# 环境准备
# ============================================================
.PHONY: install
install: backend-install frontend-install

.PHONY: backend-install
backend-install:
	python3 -m venv $(BACKEND_DIR)/.venv
	$(PIP) install --upgrade pip
	$(PIP) install -r $(BACKEND_DIR)/requirements.txt

.PHONY: frontend-install
frontend-install:
	cd $(FRONTEND_DIR) && $(NPM) install

# ============================================================
# 开发
# ============================================================
.PHONY: dev-api
dev-api:
	$(UVICORN) $(BACKEND_DIR)/app.main:app --reload --host 0.0.0.0 --port 8000

.PHONY: dev-web
dev-web:
	cd $(FRONTEND_DIR) && $(NPM) run dev

.PHONY: dev
dev:
	@echo "请分别执行：make dev-api 和 make dev-web"

# ============================================================
# 测试与检查
# ============================================================
.PHONY: test
test: test-backend test-frontend

.PHONY: test-backend
test-backend:
	cd $(BACKEND_DIR) && $(PYTHON) -m pytest

.PHONY: test-frontend
test-frontend:
	cd $(FRONTEND_DIR) && $(NPM) run test

.PHONY: lint
lint: lint-backend lint-frontend

.PHONY: lint-backend
lint-backend:
	cd $(BACKEND_DIR) && $(PYTHON) -m ruff check .

.PHONY: lint-frontend
lint-frontend:
	cd $(FRONTEND_DIR) && $(NPM) run lint

# ============================================================
# 构建
# ============================================================
.PHONY: build
build: frontend-build docker-build

.PHONY: frontend-build
frontend-build:
	cd $(FRONTEND_DIR) && $(NPM) run build

.PHONY: docker-build
docker-build:
	$(DOCKER_COMPOSE) build

# ============================================================
# Docker Compose 运维
# ============================================================
.PHONY: up
up:
	$(DOCKER_COMPOSE) up --build -d

.PHONY: down
down:
	$(DOCKER_COMPOSE) down

.PHONY: logs
logs:
	$(DOCKER_COMPOSE) logs -f

.PHONY: ps
ps:
	$(DOCKER_COMPOSE) ps

# ============================================================
# 清理
# ============================================================
.PHONY: clean
clean:
	$(RM) -rf $(FRONTEND_DIR)/dist
	$(RM) -rf $(BACKEND_DIR)/__pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

# ============================================================
# 部署
# ============================================================
REMOTE_HOST ?= user@server
REMOTE_DIR ?= /opt/$(PROJECT_NAME)

.PHONY: deploy
deploy: build
	ssh $(REMOTE_HOST) "mkdir -p $(REMOTE_DIR)"
	scp -r docker-compose.yml $(BACKEND_DIR)/Dockerfile $(FRONTEND_DIR)/Dockerfile $(FRONTEND_DIR)/nginx.conf $(REMOTE_HOST):$(REMOTE_DIR)/
	ssh $(REMOTE_HOST) "cd $(REMOTE_DIR) && $(DOCKER_COMPOSE) up -d"

# ============================================================
# NAS 部署
# ============================================================
NAS_HOST ?= root@nas-ip
NAS_DIR ?= /volume1/docker/$(PROJECT_NAME)

.PHONY: nas-build
nas-build:
	$(DOCKER_COMPOSE) build

.PHONY: nas-export
nas-export: nas-build
	docker save $(PROJECT_NAME)-api $(PROJECT_NAME)-web -o images.tar

.PHONY: nas-push
nas-push: nas-export
	scp images.tar $(NAS_HOST):$(NAS_DIR)/

.PHONY: nas-deploy
nas-deploy: nas-push
	ssh $(NAS_HOST) "cd $(NAS_DIR) && docker load -i images.tar && $(DOCKER_COMPOSE) up -d"
```

---

# 附录 A：Makefile 常用速查表

## A.1 常用自动变量

| 变量 | 含义 |
|------|------|
| `$@` | 目标名 |
| `$<` | 第一个依赖 |
| `$^` | 所有依赖（去重） |
| `$?` | 比目标新的依赖 |
| `$*` | 模式匹配中的主干 |
| `$(@D)` | 目标目录 |
| `$(@F)` | 目标文件名 |

## A.2 常用函数

| 函数 | 示例 | 结果 |
|------|------|------|
| `$(subst)` | `$(subst foo,bar,foofoo)` | `barbar` |
| `$(patsubst)` | `$(patsubst %.c,%.o,a.c b.c)` | `a.o b.o` |
| `$(dir)` | `$(dir src/a.c)` | `src/` |
| `$(notdir)` | `$(notdir src/a.c)` | `a.c` |
| `$(basename)` | `$(basename src/a.c)` | `src/a` |
| `$(wildcard)` | `$(wildcard *.c)` | 所有 `.c` 文件 |
| `$(shell)` | `$(shell date)` | 当前日期 |
| `$(foreach)` | `$(foreach v,a b c,$(v).o)` | `a.o b.o c.o` |
| `$(call)` | `$(call myfunc,arg1)` | 调用自定义函数 |
| `$(info)` | `$(info hello)` | 打印信息 |
| `$(warning)` | `$(warning hello)` | 打印警告 |
| `$(error)` | `$(error stop)` | 停止构建 |

## A.3 常用命令行选项

| 选项 | 含义 |
|------|------|
| `-n` | 只打印命令，不执行 |
| `-d` | 打印调试信息 |
| `-k` | 遇到错误继续执行 |
| `-j N` | 并行执行 N 个任务 |
| `-f file` | 指定 Makefile |
| `-C dir` | 进入目录后执行 |

## A.4 推荐书目汇总

| 主题 | 入门 | 进阶 | 精通 |
|------|------|------|------|
| Makefile | GNU Make 官方 Tutorial | 《GNU Make 项目管理》 | GNU Make 官方手册 |
| Linux | 《鸟哥的 Linux 私房菜》 | 《Linux 命令行与 Shell 脚本编程大全》 | 《UNIX 环境高级编程》 |
| Docker | 《Docker 技术入门与实战》 | 《Docker 进阶与实战》 | Docker 官方文档 |
| Nginx | 《Nginx 入门教程》 | 《Nginx 高性能 Web 服务器详解》 | Nginx 官方文档 |
| CI/CD | GitHub Actions 官方文档 | 《GitHub Actions 实战》 | 《持续交付 2.0》 |
| Linux 服务器 | 《Linux 服务器运维实战》 | 《鸟哥的 Linux 私房菜（服务器篇）》 | 《SRE：Google 运维解密》 |

---

# 附录 B：项目闯关清单

完成以下任务，即可掌握本书核心内容：

- [ ] 能解释 `Makefile` 中 `.PHONY` 的作用。
- [ ] 能写出包含 `build`、`test`、`clean` 的基本 Makefile。
- [ ] 能使用 `$@`、`$<` 等自动变量。
- [ ] 能在 `Makefile` 中使用变量和条件判断。
- [ ] 能用 `make -j` 并行执行任务。
- [ ] 能读懂本项目 `Makefile` 的每条命令。
- [ ] 能独立编写 `Dockerfile` 和 `docker-compose.yml`。
- [ ] 能用 `docker compose up -d` 启动本项目。
- [ ] 能优化 Docker 镜像体积（多阶段构建、slim/alpine 基础镜像）。
- [ ] 能用 Makefile 把项目部署到一台云服务器。
- [ ] 能构建镜像 tar 包并导入绿联 NAS 的 Container Manager。
- [ ] 能写一个 CI/CD 工作流，调用 Makefile 完成测试与构建。
- [ ] 能根据项目需求设计一套完整的 Makefile 命令体系。

---

> 文档版本：基于 GNU Make 4.x、Docker Compose v2、Docker 24.x 整理。建议结合实践，把每个章节后的“动手练习”都做一遍。
