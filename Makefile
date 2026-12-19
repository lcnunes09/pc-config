.PHONY: test check-public check hooks
# PC_SKILLS_FILE pins the starter list, so a personal list on this machine
# cannot change test results.
test: ## Run the pc CLI tests
	PC_SKILLS_FILE=claude/skills.json PYTHONPATH=cli python3 -m unittest discover -s tests -v

check-public: ## Fail if tracked files hold secrets or personal data
	PYTHONPATH=cli python3 -m pc_cli.guard

check: test check-public ## Everything CI runs that can run locally

hooks: ## Run the public-repo checks before every commit
	git config core.hooksPath .githooks
	@echo "Pre-commit hook installed. Add your personal words to .public-guard.local"
