IMAGE := airtype

.PHONY: build test lint shell clean

# Собрать образ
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
