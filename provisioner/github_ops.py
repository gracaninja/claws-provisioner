import os
from github import Github


class GitHubProvisioner:
    def __init__(self, token: str, org: str, templates_dir: str):
        self.github = Github(token)
        self.org_name = org
        self.templates_dir = templates_dir

    def create_friend_repo(self, friend_id: str, name: str,
                           telegram_bot_token: str, timezone: str, language: str,
                           google_services: list[str], email: str = "") -> str:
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
        )
        self._push_templates(repo, substitutions)
        return repo.full_name

    def build_substitutions(self, name: str, telegram_bot_token: str, timezone: str,
                            language: str, google_services: list[str], email: str = "") -> dict:
        return {
            "{{USER_NAME}}": name,
            "{{USER_EMAIL}}": email or "",
            "{{TELEGRAM_BOT_TOKEN}}": telegram_bot_token,
            "{{USER_TIMEZONE}}": timezone,
            "{{USER_LANGUAGE}}": language,
            "{{GOOGLE_SERVICES}}": ", ".join(google_services),
        }

    def render_templates_to_dir(self, output_dir: str, substitutions: dict):
        os.makedirs(output_dir, exist_ok=True)
        for rel_path, content in self._iter_rendered_templates(substitutions):
            target_path = os.path.join(output_dir, rel_path)
            os.makedirs(os.path.dirname(target_path), exist_ok=True)
            with open(target_path, "w") as f:
                f.write(content)

    def _push_templates(self, repo, substitutions: dict):
        for rel_path, content in self._iter_rendered_templates(substitutions):
            repo.create_file(path=rel_path, message=f"Add {rel_path}", content=content)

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
