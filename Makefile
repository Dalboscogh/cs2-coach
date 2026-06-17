.PHONY: install install-dev jupyter steam analyze maps clean

# Instalar dependências (venv)
install:
	python3 -m venv .venv
	.venv/bin/pip install -e .

install-dev:
	python3 -m venv .venv
	.venv/bin/pip install -e ".[dev]"

# Iniciar Jupyter
jupyter:
	.venv/bin/jupyter notebook notebooks/

# Baixar imagens de radar dos mapas
maps:
	.venv/bin/python scripts/fetch_radar_maps.py

# Verificar Steam API
steam:
	.venv/bin/cs2coach steam

# Analisar demos
analyze:
	.venv/bin/cs2coach analyze data/demos/

# Análise rápida sem instalar o pacote
quick:
	.venv/bin/python scripts/quick_analyze.py

# Leetify
leetify:
	.venv/bin/cs2coach leetify profile

leetify-matches:
	.venv/bin/cs2coach leetify matches

leetify-analyze:
	.venv/bin/cs2coach leetify analyze --save

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
