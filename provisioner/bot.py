import hashlib
import logging
from urllib.parse import urlencode

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes,
    ConversationHandler, MessageHandler, filters,
)

from provisioner.engine import ProvisioningEngine

logger = logging.getLogger(__name__)

NAME, TIMEZONE, LANGUAGE, SERVICES = range(4)


def generate_friend_id(telegram_user_id: int) -> str:
    h = hashlib.sha256(str(telegram_user_id).encode()).hexdigest()[:8]
    return f"friend-{h}"


def generate_oauth_url(domain: str, friend_id: str, services: list[str]) -> str:
    params = {"state": friend_id, "services": ",".join(services)}
    return f"https://{domain}/oauth/start?{urlencode(params)}"


def format_status_message(status: dict) -> str:
    lines = ["*System Status*\n"]
    if status["friends"]:
        lines.append("*Friends:*")
        for fid, info in status["friends"].items():
            icon = "🟢" if info["container_status"] == "running" else "🔴"
            dashboard_suffix = ""
            if info.get("dashboard_port"):
                dashboard_suffix = f" (dashboard localhost:{info['dashboard_port']})"
            lines.append(f"  {icon} {info['name']}: {info['container_status']}{dashboard_suffix}")
    else:
        lines.append("No friends provisioned yet.")
    lines.append(f"\n*Pool:*")
    lines.append(f"  Model profiles: {status['pool']['model_profiles']}")
    lines.append(f"  Bot tokens: {status['pool']['bot_tokens']}")
    return "\n".join(lines)


def format_friend_details(details: dict) -> str:
    services = ", ".join(details["google_services"]) if details["google_services"] else "none"
    dashboard = f"localhost:{details['dashboard_port']}" if details.get("dashboard_port") else "not available"
    repo = details.get("github_repo") or "not created yet"
    return "\n".join([
        f"*Friend:* {details['name']} (`{details['friend_id']}`)",
        f"Status: {details['status']}",
        f"Container: {details['container_status']}",
        f"Timezone: {details['timezone']}",
        f"Language: {details['language']}",
        f"Google services: {services}",
        f"Preferred provider: {details.get('model_primary_provider') or 'default policy'}",
        f"Fallback providers: {', '.join(details.get('model_fallback_providers', [])) or 'none'}",
        f"Primary model: {details.get('primary_model_ref') or 'not assigned'}",
        f"Fallback models: {', '.join(details.get('fallback_model_refs', [])) or 'none'}",
        f"GitHub repo: {repo}",
        f"Dashboard: {dashboard}",
    ])


def parse_provider_args(args: list[str]) -> tuple[str, list[str]]:
    if len(args) < 2:
        raise ValueError("Usage: /setmodel <friend-id> <primary-provider> [fallback-provider,...]")
    primary_provider = args[1].strip().lower()
    fallback_providers = []
    for raw_value in args[2:]:
        for provider in raw_value.split(","):
            provider = provider.strip().lower()
            if provider:
                fallback_providers.append(provider)
    return primary_provider, fallback_providers


def format_provider_summary(summary: dict) -> str:
    lines = ["*Model Providers*"]
    if not summary:
        lines.append("No model profiles found.")
        return "\n".join(lines)
    for provider, counts in sorted(summary.items()):
        lines.append(f"- {provider}: {counts['available']}/{counts['total']} available")
    return "\n".join(lines)


def create_bot(token: str, admin_telegram_id: int, domain: str,
               engine: ProvisioningEngine) -> Application:
    app = Application.builder().token(token).build()

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        await update.message.reply_text(
            f"Hi {user.first_name}! I'm going to set up your personal AI assistant.\n\n"
            "First, tell me your name (how you'd like the assistant to call you):"
        )
        return NAME

    async def receive_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.user_data["name"] = update.message.text
        keyboard = [
            [InlineKeyboardButton("Europe/Lisbon", callback_data="tz:Europe/Lisbon")],
            [InlineKeyboardButton("Europe/London", callback_data="tz:Europe/London")],
            [InlineKeyboardButton("Europe/Berlin", callback_data="tz:Europe/Berlin")],
            [InlineKeyboardButton("America/New_York", callback_data="tz:America/New_York")],
        ]
        await update.message.reply_text("What's your timezone?",
                                        reply_markup=InlineKeyboardMarkup(keyboard))
        return TIMEZONE

    async def receive_timezone(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        context.user_data["timezone"] = query.data.removeprefix("tz:")
        keyboard = [
            [InlineKeyboardButton("English", callback_data="lang:English")],
            [InlineKeyboardButton("Portuguese", callback_data="lang:Portuguese")],
            [InlineKeyboardButton("Spanish", callback_data="lang:Spanish")],
        ]
        await query.edit_message_text("What language should your assistant speak?",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return LANGUAGE

    async def receive_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        context.user_data["language"] = query.data.removeprefix("lang:")
        keyboard = [
            [InlineKeyboardButton("Calendar only", callback_data="svc:calendar")],
            [InlineKeyboardButton("Gmail only", callback_data="svc:gmail")],
            [InlineKeyboardButton("Both", callback_data="svc:calendar,gmail")],
        ]
        await query.edit_message_text("Which Google services do you want to connect?",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        return SERVICES

    async def receive_services(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        services = query.data.removeprefix("svc:").split(",")
        context.user_data["services"] = services
        user = query.from_user
        friend_id = generate_friend_id(user.id)
        context.user_data["friend_id"] = friend_id
        context.user_data["telegram_user_id"] = user.id
        engine.state.create_pending_friend(
            friend_id=friend_id,
            name=context.user_data["name"],
            telegram_user_id=user.id,
            timezone=context.user_data["timezone"],
            language=context.user_data["language"],
            google_services=services,
        )
        oauth_url = generate_oauth_url(domain, friend_id, services)
        keyboard = [[InlineKeyboardButton("Connect Google", url=oauth_url)]]
        await query.edit_message_text(
            "Almost there! Tap the button below to connect your Google account.\n\n"
            "You might see a warning saying the app isn't verified — "
            "that's normal. Click 'Advanced' then 'Go to OpenClaw Hub'.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return ConversationHandler.END

    async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        summary = engine.get_status_summary()
        await update.message.reply_text(format_status_message(summary), parse_mode="Markdown")

    async def logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /logs <friend-id>")
            return
        try:
            log_text = engine.docker.get_logs(args[0], tail=30)
            await update.message.reply_text(f"```\n{log_text}\n```", parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def friend(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /friend <friend-id>")
            return
        try:
            details = engine.get_friend_details(args[0])
            await update.message.reply_text(format_friend_details(details), parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def deprovision(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /deprovision <friend-id>")
            return
        friend_id = args[0]
        try:
            engine.deprovision(friend_id)
            await update.message.reply_text(f"Deprovisioned {friend_id}.")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def providers(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        try:
            summary = engine.get_model_provider_summary()
            await update.message.reply_text(format_provider_summary(summary), parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def setmodel(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if len(args) < 2:
            await update.message.reply_text(
                "Usage: /setmodel <friend-id> <primary-provider> [fallback-provider,...]"
            )
            return
        friend_id = args[0]
        try:
            primary_provider, fallback_providers = parse_provider_args(args)
            result = engine.set_friend_model_preferences(
                friend_id=friend_id,
                primary_provider=primary_provider,
                fallback_providers=fallback_providers,
            )
            lines = [
                f"Stored model override for {friend_id}.",
                f"Primary provider: {result['primary_provider']}",
                f"Fallback providers: {', '.join(result['fallback_providers']) or 'none'}",
            ]
            if result["applies_immediately"]:
                lines.append("This will be used on the next provisioning step.")
            else:
                lines.append("This friend is already active. The running container keeps its current model until you reprovision them.")
            await update.message.reply_text("\n".join(lines))
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def clearmodel(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /clearmodel <friend-id>")
            return
        friend_id = args[0]
        try:
            result = engine.clear_friend_model_preferences(friend_id)
            lines = [f"Cleared model override for {friend_id}."]
            if result["applies_immediately"]:
                lines.append("Default policy will be used on the next provisioning step.")
            else:
                lines.append("This friend is already active. The running container keeps its current model until you reprovision them.")
            await update.message.reply_text("\n".join(lines))
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    async def reprovision(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /reprovision <friend-id>")
            return
        friend_id = args[0]
        try:
            result = engine.reprovision_friend(friend_id)
            await update.message.reply_text(
                "\n".join([
                    f"Reprovisioned {friend_id}.",
                    f"Primary model: {result['primary_model_ref']}",
                    f"Fallback models: {', '.join(result['fallback_model_refs']) or 'none'}",
                ])
            )
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name)],
            TIMEZONE: [CallbackQueryHandler(receive_timezone, pattern="^tz:")],
            LANGUAGE: [CallbackQueryHandler(receive_language, pattern="^lang:")],
            SERVICES: [CallbackQueryHandler(receive_services, pattern="^svc:")],
        },
        fallbacks=[CommandHandler("start", start)],
    )
    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("logs", logs))
    app.add_handler(CommandHandler("friend", friend))
    app.add_handler(CommandHandler("deprovision", deprovision))
    app.add_handler(CommandHandler("providers", providers))
    app.add_handler(CommandHandler("setmodel", setmodel))
    app.add_handler(CommandHandler("clearmodel", clearmodel))
    app.add_handler(CommandHandler("reprovision", reprovision))
    return app
