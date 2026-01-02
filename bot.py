import discord
from discord.ext import commands, tasks
import json
import os
from datetime import datetime, timedelta

TOKEN = os.getenv("DISCORD_TOKEN")
DATA_FILE = "data.json"

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ------------------ DATA ------------------

def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, "r") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

reminders = load_data()

# ------------------ HELPERS ------------------

def is_admin(member: discord.Member):
    perms = member.guild_permissions
    return perms.administrator or perms.manage_guild

# ------------------ VIEW ------------------

class DoneView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=None)
        self.user_id = str(user_id)

    @discord.ui.button(label="✅ Done", style=discord.ButtonStyle.success)
    async def done(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message(
                "This button isn’t for you.",
                ephemeral=True
            )
            return

        reminders[self.user_id]["next_time"] = (
            datetime.utcnow() +
            timedelta(days=reminders[self.user_id]["interval_days"])
        ).isoformat()

        save_data(reminders)

        await interaction.response.send_message(
            "✅ Done! I’ll remind you again later."
        )

# ------------------ LOOP ------------------

@tasks.loop(minutes=1)
async def reminder_loop():
    now = datetime.utcnow()

    for user_id, data in list(reminders.items()):
        next_time = datetime.fromisoformat(data["next_time"])
        if now >= next_time:
            channel = bot.get_channel(data["channel_id"])
            user = await bot.fetch_user(int(user_id))

            view = DoneView(user_id)
            await channel.send(
                f"{user.mention} {data['message']}",
                view=view
            )

            reminders[user_id]["next_time"] = (
                now + timedelta(days=data["interval_days"])
            ).isoformat()

            save_data(reminders)

# ------------------ ADMIN COMMANDS ------------------

@bot.tree.command(name="admin_setup")
async def admin_setup(
    interaction: discord.Interaction,
    user: discord.User,
    message: str,
    interval_days: int = 7
):
    """Admin: create or overwrite a reminder for a user"""

    if not is_admin(interaction.user):
        await interaction.response.send_message(
            "❌ You don’t have permission to do this.",
            ephemeral=True
        )
        return

    reminders[str(user.id)] = {
        "channel_id": interaction.channel.id,
        "message": message,
        "interval_days": interval_days,
        "next_time": (
            datetime.utcnow() + timedelta(days=interval_days)
        ).isoformat()
    }

    save_data(reminders)

    await interaction.response.send_message(
        f"✅ Reminder set for {user.mention}\n"
        f"Message: **{message}**\n"
        f"Interval: **{interval_days} days**",
        ephemeral=True
    )

@bot.tree.command(name="admin_edit_message")
async def admin_edit_message(
    interaction: discord.Interaction,
    user: discord.User,
    new_message: str
):
    """Admin: edit a user’s reminder message"""

    if not is_admin(interaction.user):
        await interaction.response.send_message(
            "❌ You don’t have permission.",
            ephemeral=True
        )
        return

    uid = str(user.id)
    if uid not in reminders:
        await interaction.response.send_message(
            "❌ This user has no reminder.",
            ephemeral=True
        )
        return

    reminders[uid]["message"] = new_message
    save_data(reminders)

    await interaction.response.send_message(
        f"✏️ Message updated for {user.mention}",
        ephemeral=True
    )

@bot.tree.command(name="admin_stop")
async def admin_stop(
    interaction: discord.Interaction,
    user: discord.User
):
    """Admin: stop a user’s reminder"""

    if not is_admin(interaction.user):
        await interaction.response.send_message(
            "❌ You don’t have permission.",
            ephemeral=True
        )
        return

    uid = str(user.id)
    if uid in reminders:
        del reminders[uid]
        save_data(reminders)
        await interaction.response.send_message(
            f"🛑 Reminder stopped for {user.mention}",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            "User has no reminder.",
            ephemeral=True
        )

# ------------------ EVENTS ------------------

@bot.event
async def on_ready():
    await bot.tree.sync()
    reminder_loop.start()
    print(f"Logged in as {bot.user}")

bot.run(TOKEN)
