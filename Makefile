.PHONY: test check-public check hooks
# PC_SKILLS_FILE pins the starter list, so a personal list on this machine
# cannot change test results.
test: ## Run the pc CLI tests
	PC_SKILLS_FILE=claude/skills.json PYTHONPATH=cli python3 -m unittest discover -s tests -v

# Commit messages to check: the ones not on origin/main yet. CI sets its own range.
# Empty (no origin/main, as in a repo without a remote) means only files are checked.
COMMITS ?= $(shell git rev-parse -q --verify origin/main >/dev/null && echo origin/main..HEAD)
export COMMITS

check-public: ## Fail if tracked files or new commit messages hold secrets or personal data
	PYTHONPATH=cli python3 -m pc_cli.guard $(if $(COMMITS),--commits "$$COMMITS")

check: test check-public ## Everything CI runs that can run locally

hooks: ## Run the public-repo checks on every commit
	git config core.hooksPath .githooks
	@echo "Git hooks installed. Add your personal words to .public-guard.local"
