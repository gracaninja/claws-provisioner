import os
import json
from github import Github
from github.GithubException import GithubException


class GitHubProvisioner:
    def __init__(self, token: str, org: str, templates_dir: str):
        self.github = Github(token)
        self.org_name = org
        self.templates_dir = templates_dir

    def create_friend_repo(self, friend_id: str, name: str,
                           telegram_bot_token: str, timezone: str, language: str,
                           google_services: list[str], email: str = "",
                           model_config: dict | None = None) -> str:
        org = self.github.get_organization(self.org_name)
        repo = org.create_repo(name=friend_id, private=True,
                               description=f"OpenClaw config for {name}", auto_init=False)

        substitutions = self.build_substitutions(
            name=name,
            email=email,
            telegram_bot_token=telegram_bot_token,
            timezone=timezone,
            language=language,
            google_services=google_services,
            model_config=model_config,
        )
        self._push_templates(repo, substitutions)
        return repo.full_name

    def build_substitutions(self, name: str, telegram_bot_token: str, timezone: str,
                            language: str, google_services: list[str], email: str = "",
                            model_config: dict | None = None) -> dict:
        model_config = model_config or {
            "primary_model_ref": "anthropic/claude-sonnet-4-5-20250929",
            "fallback_model_refs": [],
            "providers": {},
            "allowlist": {"anthropic/claude-sonnet-4-5-20250929": {"alias": "primary"}},
        }
        return {
            "{{USER_NAME}}": name,
            "{{USER_EMAIL}}": email or "",
            "{{TELEGRAM_BOT_TOKEN}}": telegram_bot_token,
            "{{USER_TIMEZONE}}": timezone,
            "{{USER_LANGUAGE}}": language,
            "{{GOOGLE_SERVICES}}": ", ".join(google_services),
            "{{PRIMARY_MODEL_REF}}": model_config["primary_model_ref"],
            "{{FALLBACK_MODELS_JSON}}": json.dumps(model_config["fallback_model_refs"]),
            "{{MODEL_PROVIDERS_JSON}}": json.dumps(model_config["providers"], indent=2),
            "{{MODEL_ALLOWLIST_JSON}}": json.dumps(model_config["allowlist"], indent=2),
        }

    def render_templates_to_dir(self, output_dir: str, substitutions: dict):
        os.makedirs(output_dir, exist_ok=True)
        for rel_path, content in self._iter_rendered_templates(substitutions):
            target_path = os.path.join(output_dir, rel_path)
            os.makedirs(os.path.dirname(target_path), exist_ok=True)
            with open(target_path, "w") as f:
                f.write(content)

    def update_friend_repo(self, friend_id: str, name: str,
                           telegram_bot_token: str, timezone: str, language: str,
                           google_services: list[str], email: str = "",
                           model_config: dict | None = None):
        org = self.github.get_organization(self.org_name)
        repo = org.get_repo(friend_id)
        substitutions = self.build_substitutions(
            name=name,
            email=email,
            telegram_bot_token=telegram_bot_token,
            timezone=timezone,
            language=language,
            google_services=google_services,
            model_config=model_config,
        )
        self._sync_templates(repo, substitutions)

    def _push_templates(self, repo, substitutions: dict):
        for rel_path, content in self._iter_rendered_templates(substitutions):
            repo.create_file(path=rel_path, message=f"Add {rel_path}", content=content)

    def _sync_templates(self, repo, substitutions: dict):
        for rel_path, content in self._iter_rendered_templates(substitutions):
            try:
                existing = repo.get_contents(rel_path)
                repo.update_file(
                    path=rel_path,
                    message=f"Update {rel_path}",
                    content=content,
                    sha=existing.sha,
                )
            except GithubException as exc:
                if exc.status == 404:
                    repo.create_file(path=rel_path, message=f"Add {rel_path}", content=content)
                else:
                    raise

    def _iter_rendered_templates(self, substitutions: dict):
        for root, _dirs, files in os.walk(self.templates_dir):
            for filename in files:
                filepath = os.path.join(root, filename)
                rel_path = os.path.relpath(filepath, self.templates_dir)
                with open(filepath, "r") as f:
                    content = f.read()
                for placeholder, value in substitutions.items():
                    content = content.replace(placeholder, value)
                yield rel_path, content

    def delete_repo(self, friend_id: str):
        org = self.github.get_organization(self.org_name)
        repo = org.get_repo(friend_id)
        repo.edit(archived=True)
