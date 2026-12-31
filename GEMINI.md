# Project Development & Deployment Guidelines

Whenever updating or adding a new feature to this project, follow this required workflow:

1. **Save all updated project files**: Ensure all modified, newly created, and configuration files are properly saved and persisted.
2. **Check for errors**:
   - Run type checks, linter, tests, and build commands (appropriate to the project's stack) before committing.
   - Verify that there are no broken imports, syntax errors, or regressions.
3. **Commit the changes to GitHub**:
   - Stage the appropriate files (`git add`).
   - Create clean, clear, and descriptive commit messages summarizing the updates.
4. **Push the changes to the connected main branch**:
   - Push commits to the remote GitHub repository's main branch (e.g. `git push origin main` or default branch).
5. **Confirm when the GitHub push is successful**:
   - Provide explicit confirmation including commit message/hash, pushed branch, and verification of a successful push.

## Critical Safety Constraints
- **Preserve Existing Features**: Do not delete, overwrite, or regress existing features or working code unless explicitly requested.
- **Security & Secret Protection**: Never commit or expose API keys, access tokens, service account credentials, secrets, or `.env` files containing sensitive values. Always ensure secret files are listed in `.gitignore`.
