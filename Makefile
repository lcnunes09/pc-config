.PHONY: test
test: ## Run the pc CLI tests
	PYTHONPATH=cli python3 -m unittest discover -s tests -v
