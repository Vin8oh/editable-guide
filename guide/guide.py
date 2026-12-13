
import discord
from discord.ext import commands

from core import checks
from core.models import PermissionLevel


GUIDE_CHANNEL_ID = 1509538903634350150
GUIDE_DOCUMENT_ID = "main"

DEFAULT_TITLE = "Modmail Staff Guide"
DEFAULT_CONTENT = (
    "The staff guide has not been written yet.\n\n"
    "Use `.guide edit` to add the guide content."
)


def make_guide_embed(title, content, editor=None):
    description = content or "The guide is currently empty."

    embed = discord.Embed(
        title=title[:256],
        description=description[:4000],
        color=discord.Color.blurple(),
    )

    if editor:
        embed.set_footer(text=f"Last updated by {editor}")
    else:
        embed.set_footer(text="Modmail Staff Guide")

    return embed


# ==============================
# TITLE EDITING MODAL
# ==============================

class GuideTitleModal(discord.ui.Modal):
    def __init__(self, cog, current_title):
        super().__init__(title="Edit Guide Title", timeout=300)
        self.cog = cog

        self.title_input = discord.ui.TextInput(
            label="Guide Title",
            default=current_title[:256],
            max_length=256,
            required=True,
        )

        self.add_item(self.title_input)

    async def on_submit(self, interaction):
        if not await self.cog.has_interaction_permission(
            interaction, PermissionLevel.MODERATOR
        ):
            return await interaction.response.send_message(
                "You need Moderator permissions or higher.",
                ephemeral=True,
            )

        title = self.title_input.value.strip()

        if not title:
            return await interaction.response.send_message(
                "The title cannot be empty.",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)

        await self.cog.coll.update_one(
            {"_id": GUIDE_DOCUMENT_ID},
            {"$set": {"title": title}},
            upsert=True,
        )

        message = await self.cog.publish_to_channel(
            editor=interaction.user.display_name
        )

        if message is None:
            return await interaction.followup.send(
                "Title saved, but I couldn't update the guide channel.",
                ephemeral=True,
            )

        await interaction.followup.send(
            "Guide title successfully updated!",
            ephemeral=True,
        )


# ==============================
# CONTENT EDITING MODAL
# ==============================

class GuideContentModal(discord.ui.Modal):
    def __init__(self, cog, current_content):
        super().__init__(title="Edit Guide Content", timeout=300)
        self.cog = cog

        self.content_input = discord.ui.TextInput(
            label="Guide Content",
            style=discord.TextStyle.paragraph,
            placeholder="Write your staff guide here...",
            default=current_content[:4000],
            max_length=4000,
            required=False,
        )

        self.add_item(self.content_input)

    async def on_submit(self, interaction):
        if not await self.cog.has_interaction_permission(
            interaction, PermissionLevel.MODERATOR
        ):
            return await interaction.response.send_message(
                "You need Moderator permissions or higher.",
                ephemeral=True,
            )

        content = self.content_input.value

        await interaction.response.defer(ephemeral=True)

        await self.cog.coll.update_one(
            {"_id": GUIDE_DOCUMENT_ID},
            {"$set": {"content": content}},
            upsert=True,
        )

        message = await self.cog.publish_to_channel(
            editor=interaction.user.display_name
        )

        if message is None:
            return await interaction.followup.send(
                "Content saved, but I couldn't update the guide channel.",
                ephemeral=True,
            )

        await interaction.followup.send(
            "Guide content successfully updated!",
            ephemeral=True,
        )


# ==============================
# INTERACTIVE EDITOR
# ==============================

class GuideEditorView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog

    async def interaction_check(self, interaction):
        allowed = await self.cog.has_interaction_permission(
            interaction, PermissionLevel.MODERATOR
        )

        if not allowed:
            await interaction.response.send_message(
                "You need Moderator permissions or higher to use this editor.",
                ephemeral=True,
            )

        return allowed

    @discord.ui.button(
        label="Edit Title",
        style=discord.ButtonStyle.secondary,
        row=0,
    )
    async def edit_title(self, interaction, button):
        record = await self.cog.get_record()

        await interaction.response.send_modal(
            GuideTitleModal(
                self.cog,
                record.get("title", DEFAULT_TITLE),
            )
        )

    @discord.ui.button(
        label="Edit Content",
        style=discord.ButtonStyle.primary,
        row=0,
    )
    async def edit_content(self, interaction, button):
        record = await self.cog.get_record()

        await interaction.response.send_modal(
            GuideContentModal(
                self.cog,
                record.get("content", DEFAULT_CONTENT),
            )
        )

    @discord.ui.button(
        label="Preview",
        style=discord.ButtonStyle.success,
        row=1,
    )
    async def preview(self, interaction, button):
        record = await self.cog.get_record()

        await interaction.response.send_message(
            embed=make_guide_embed(
                record.get("title", DEFAULT_TITLE),
                record.get("content", DEFAULT_CONTENT),
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Publish",
        style=discord.ButtonStyle.primary,
        row=1,
    )
    async def publish(self, interaction, button):
        await interaction.response.defer(ephemeral=True)

        message = await self.cog.publish_to_channel(
            editor=interaction.user.display_name
        )

        if message is None:
            return await interaction.followup.send(
                "I couldn't publish the guide. Check the bot's channel permissions.",
                ephemeral=True,
            )

        await interaction.followup.send(
            f"Guide published successfully: {message.jump_url}",
            ephemeral=True,
        )

    @discord.ui.button(
        label="Close",
        style=discord.ButtonStyle.danger,
        row=1,
    )
    async def close_editor(self, interaction, button):
        await interaction.response.edit_message(
            content="Guide editor closed.",
            embed=None,
            view=None,
        )


# ==============================
# MAIN PLUGIN
# ==============================

class EditableGuide(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.coll = bot.api.get_plugin_partition(self)
        self._startup_synced = False

    # --------------------------
    # DATABASE
    # --------------------------

    async def get_record(self):
        record = await self.coll.find_one(
            {"_id": GUIDE_DOCUMENT_ID}
        )

        if record is None:
            record = {
                "_id": GUIDE_DOCUMENT_ID,
                "title": DEFAULT_TITLE,
                "content": DEFAULT_CONTENT,
                "channel_id": GUIDE_CHANNEL_ID,
                "message_id": None,
            }

            await self.coll.insert_one(record)

        return record

    # --------------------------
    # GUIDE CHANNEL
    # --------------------------

    async def get_guide_channel(self):
        channel = self.bot.get_channel(GUIDE_CHANNEL_ID)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(
                    GUIDE_CHANNEL_ID
                )
            except (
                discord.NotFound,
                discord.Forbidden,
                discord.HTTPException,
            ):
                return None

        if not isinstance(channel, discord.TextChannel):
            return None

        return channel

    # --------------------------
    # PUBLISH GUIDE
    # --------------------------

    async def publish_to_channel(self, editor=None):
        record = await self.get_record()
        channel = await self.get_guide_channel()

        if channel is None:
            return None

        embed = make_guide_embed(
            record.get("title", DEFAULT_TITLE),
            record.get("content", DEFAULT_CONTENT),
            editor=editor,
        )

        message = None
        message_id = record.get("message_id")

        if message_id:
            try:
                message = await channel.fetch_message(
                    int(message_id)
                )
            except (
                discord.NotFound,
                discord.Forbidden,
                discord.HTTPException,
                ValueError,
            ):
                message = None

        try:
            if message is None:
                # Public guide has NO editor button.
                message = await channel.send(
                    embed=embed
                )
            else:
                # Remove any old buttons from previous versions.
                await message.edit(
                    embed=embed,
                    view=None,
                )

        except (
            discord.Forbidden,
            discord.HTTPException,
        ):
            return None

        await self.coll.update_one(
            {"_id": GUIDE_DOCUMENT_ID},
            {
                "$set": {
                    "channel_id": GUIDE_CHANNEL_ID,
                    "message_id": message.id,
                }
            },
            upsert=True,
        )

        return message

    # --------------------------
    # INTERACTION PERMISSIONS
    # --------------------------

    async def has_interaction_permission(
        self, interaction, required_level
    ):
        user = interaction.user

        if await self.bot.is_owner(user):
            return True

        guild = interaction.guild

        member = guild.get_member(user.id) if guild else None

        if member is None:
            return False

        if (
            required_level is not PermissionLevel.OWNER
            and member.guild_permissions.administrator
            and guild == self.bot.modmail_guild
        ):
            return True

        command_name = (
            "guide reset"
            if required_level is PermissionLevel.ADMINISTRATOR
            else "guide edit"
        )

        permission_level = self.bot.command_perm(command_name)

        if permission_level is PermissionLevel.INVALID:
            permission_level = required_level

        command_permissions = self.bot.config["command_permissions"]
        checkables = {*member.roles, member}

        if command_name in command_permissions:
            allowed_ids = command_permissions[command_name]

            if -1 in allowed_ids or any(
                str(item.id) in allowed_ids
                for item in checkables
            ):
                return True

        level_permissions = self.bot.config["level_permissions"]

        for level in PermissionLevel:
            if (
                level >= permission_level
                and level.name in level_permissions
            ):
                allowed_ids = level_permissions[level.name]

                if -1 in allowed_ids or any(
                    str(item.id) in allowed_ids
                    for item in checkables
                ):
                    return True

        return False

    # --------------------------
    # STARTUP
    # --------------------------

    @commands.Cog.listener()
    async def on_ready(self):
        if self._startup_synced:
            return

        self._startup_synced = True

        record = await self.get_record()
        message_id = record.get("message_id")

        if not message_id:
            return

        channel = await self.get_guide_channel()

        if channel is None:
            return

        try:
            message = await channel.fetch_message(
                int(message_id)
            )

            # Remove the old public editor button.
            await message.edit(view=None)

        except (
            discord.NotFound,
            discord.Forbidden,
            discord.HTTPException,
            ValueError,
        ):
            pass

    # --------------------------
    # .GUIDE
    # --------------------------

    @commands.group(
        name="guide",
        invoke_without_command=True,
    )
    async def guide(self, ctx):
        """View the current Modmail staff guide."""

        record = await self.get_record()

        message = await self.publish_to_channel()

        if message is not None:
            await ctx.send(
                embed=make_guide_embed(
                    record.get("title", DEFAULT_TITLE),
                    record.get("content", DEFAULT_CONTENT),
                ),
                content=f"Staff guide: {message.jump_url}",
            )
        else:
            await ctx.send(
                embed=make_guide_embed(
                    record.get("title", DEFAULT_TITLE),
                    record.get("content", DEFAULT_CONTENT),
                )
            )

    # --------------------------
    # .GUIDE EDIT
    # --------------------------

    @guide.command(name="edit")
    @checks.has_permissions(PermissionLevel.MODERATOR)
    async def guide_edit(self, ctx):
        """Open the interactive staff guide editor."""

        record = await self.get_record()

        await ctx.send(
            content="**Modmail Staff Guide Editor**",
            embed=make_guide_embed(
                record.get("title", DEFAULT_TITLE),
                record.get("content", DEFAULT_CONTENT),
            ),
            view=GuideEditorView(self),
        )

    # --------------------------
    # .GUIDE PUBLISH
    # --------------------------

    @guide.command(name="publish")
    @checks.has_permissions(PermissionLevel.MODERATOR)
    async def guide_publish(self, ctx):
        """Publish or update the staff guide."""

        message = await self.publish_to_channel(
            editor=ctx.author.display_name
        )

        if message is None:
            return await ctx.send(
                "I couldn't publish the guide. Check my channel permissions."
            )

        await ctx.send(
            f"Guide published successfully: {message.jump_url}"
        )

    # --------------------------
    # .GUIDE RESET
    # --------------------------

    @guide.command(name="reset")
    @checks.has_permissions(PermissionLevel.ADMINISTRATOR)
    async def guide_reset(self, ctx):
        """Reset the staff guide."""

        await self.coll.update_one(
            {"_id": GUIDE_DOCUMENT_ID},
            {
                "$set": {
                    "title": DEFAULT_TITLE,
                    "content": DEFAULT_CONTENT,
                    "channel_id": GUIDE_CHANNEL_ID,
                },
                "$setOnInsert": {
                    "message_id": None,
                },
            },
            upsert=True,
        )

        message = await self.publish_to_channel(
            editor=ctx.author.display_name
        )

        if message is None:
            return await ctx.send(
                "The guide was reset in storage, but I couldn't update the channel message."
            )

        await ctx.send(
            "The staff guide has been reset successfully."
        )


# ==============================
# PLUGIN SETUP
# ==============================

async def setup(bot):
    await bot.add_cog(EditableGuide(bot))
