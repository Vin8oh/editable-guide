
from .editable_guide import EditableGuide


async def setup(bot):
    await bot.add_cog(EditableGuide(bot))
