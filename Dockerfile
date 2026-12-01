FROM python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv

WORKDIR /app

# Use the image's own Python and don't keep uv's download cache in the image
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH"

COPY ./src .

RUN groupadd -r adventofcode && useradd --no-log-init -r -g adventofcode adventofcode
USER adventofcode

CMD [ "python3", "main.py" ]
