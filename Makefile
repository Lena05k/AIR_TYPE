IMAGE   := airtype
PYTHON  := python3

.PHONY: install build test lint shell clean

# Создать venv и поставить зависимости локально (macOS / Linux)
install:
	$(PYTHON) -m venv venv
	venv/bin/pip install --upgrade pip
	venv/bin/pip install -r requirements.txt
	@echo "Готово. Активируй окружение: source venv/bin/activate"

# Собрать Docker-образ для тестов
build:
	docker build -t $(IMAGE) .

# Запустить тесты в контейнере
test: build
	docker run --rm $(IMAGE)

# Линтер (ruff, если установлен в образе)
lint: build
	docker run --rm $(IMAGE) sh -c "pip install -q ruff && ruff check ."

# Интерактивная оболочка внутри контейнера
shell: build
	docker run --rm -it -v $(PWD):/app $(IMAGE) bash

# Удалить образ
clean:
	docker rmi -f $(IMAGE) 2>/dev/null || true
