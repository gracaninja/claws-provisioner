import asyncio
import logging
import os
import threading
import time

import uvicorn
from dotenv import load_dotenv
from telegram import Bot

from provisioner.bot import create_bot
from provisioner.engine import ProvisioningEngine
from provisioner.monitor import HealthChecker
from provisioner.oauth import create_oauth_app

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    provisioner_bot_token = os.environ["PROVISIONER_BOT_TOKEN"]
    admin_telegram_id = int(os.environ["ADMIN_TELEGRAM_ID"])
    domain = os.environ["DOMAIN"]
    google_client_id = os.environ["GOOGLE_CLIENT_ID"]
    google_client_secret = os.environ["GOOGLE_CLIENT_SECRET"]
    github_token = os.environ["GITHUB_TOKEN"]
    github_org = os.environ.get("GITHUB_ORG", "openclaw-hub")
    secrets_dir = os.environ.get("SECRETS_DIR", "/opt/openclaw/secrets")
    state_file = os.environ.get("STATE_FILE", "/opt/openclaw/state/state.json")
    key_pool_dir = os.environ.get("KEY_POOL_DIR", "/opt/openclaw/secrets/key-pool")
    model_pool_dir = os.environ.get("MODEL_POOL_DIR", "/opt/openclaw/secrets/model-pool")
    bot_pool_dir = os.environ.get("BOT_POOL_DIR", "/opt/openclaw/secrets/bot-pool")
    templates_dir = os.environ.get("TEMPLATES_DIR", "./templates")
    default_model_primary_provider = os.environ.get("MODEL_PRIMARY_PROVIDER", "")
    default_model_fallback_providers = os.environ.get("MODEL_FALLBACK_PROVIDERS", "")

    if not os.path.exists(state_file):
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        with open(state_file, "w") as f:
            f.write('{"friends": {}}')

    engine = ProvisioningEngine(
        github_token=github_token,
        github_org=github_org,
        docker_image="openclaw-instance:latest",
        state_file=state_file,
        key_pool_dir=key_pool_dir,
        bot_pool_dir=bot_pool_dir,
        templates_dir=templates_dir,
        secrets_dir=secrets_dir,
        model_pool_dir=model_pool_dir,
        default_model_primary_provider=default_model_primary_provider,
        default_model_fallback_providers=default_model_fallback_providers,
    )
    bot_app = None

    async def on_oauth_complete(friend_id: str, oauth_data: dict):
        logger.info(f"OAuth complete for {friend_id}")
        friend = engine.state.get_friend(friend_id)
        try:
            result = engine.provision(
                friend_id=friend_id,
                name=friend["name"],
                email=oauth_data.get("email") or friend.get("email", ""),
                telegram_user_id=friend["telegram_user_id"],
                timezone=friend.get("timezone", "UTC"),
                language=friend.get("language", "English"),
                google_services=oauth_data["services"],
            )
        except Exception:
            engine.state.update_status(friend_id, "failed")
            logger.exception("Provisioning failed for %s", friend_id)
            await bot_app.bot.send_message(
                chat_id=friend["telegram_user_id"],
                text="I hit an error while finishing your assistant setup. I’ve notified the admin.",
            )
            await bot_app.bot.send_message(
                chat_id=admin_telegram_id,
                text=f"Provisioning failed for {friend_id}. Check logs for details.",
            )
            return

        assistant_link = None
        try:
            assistant_bot = Bot(token=result["bot_token"])
            assistant_username = (await assistant_bot.get_me()).username
            if assistant_username:
                assistant_link = f"https://t.me/{assistant_username}"
        except Exception:
            logger.exception("Failed to look up bot username for %s", friend_id)

        message_lines = [
            "Your assistant is ready.",
            "",
        ]
        if assistant_link:
            message_lines.append(f"Talk to it here: {assistant_link}")
        else:
            message_lines.append("Your assistant bot is provisioned, but I couldn't fetch its direct link yet.")
        await bot_app.bot.send_message(
            chat_id=friend["telegram_user_id"],
            text="\n".join(message_lines),
        )
        logger.info(f"Provisioning complete for {friend_id}: {result}")

    oauth_app = create_oauth_app(
        client_id=google_client_id,
        client_secret=google_client_secret,
        redirect_uri=f"https://{domain}/oauth/callback",
        secrets_dir=secrets_dir,
        on_oauth_complete=on_oauth_complete,
    )

    bot_app = create_bot(
        token=provisioner_bot_token,
        admin_telegram_id=admin_telegram_id,
        domain=domain,
        engine=engine,
    )

    health_checker = HealthChecker(engine.docker)

    def health_check_loop():
        last_alert_state = None
        while True:
            try:
                unhealthy = health_checker.check()
                current_state = tuple(sorted((c["friend_id"], c["status"]) for c in unhealthy))
                if unhealthy and current_state != last_alert_state:
                    asyncio.run(
                        bot_app.bot.send_message(
                            chat_id=admin_telegram_id,
                            text=health_checker.format_alert(unhealthy),
                            parse_mode="Markdown",
                        )
                    )
                elif last_alert_state and not unhealthy:
                    asyncio.run(
                        bot_app.bot.send_message(
                            chat_id=admin_telegram_id,
                            text="✅ All provisioned containers are healthy again.",
                        )
                    )
                last_alert_state = current_state
            except Exception:
                logger.exception("Health check loop failed")
            time.sleep(60)

    oauth_thread = threading.Thread(
        target=uvicorn.run,
        args=(oauth_app,),
        kwargs={"host": "0.0.0.0", "port": 8080, "log_level": "info"},
        daemon=True,
    )
    oauth_thread.start()
    logger.info("OAuth server started on port 8080")

    monitor_thread = threading.Thread(target=health_check_loop, daemon=True)
    monitor_thread.start()
    logger.info("Health check loop started")

    logger.info("Starting Telegram provisioner bot...")
    bot_app.run_polling()


if __name__ == "__main__":
    main()
