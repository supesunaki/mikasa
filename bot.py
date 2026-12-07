import json
import os
from pathlib import Path
import discord
from google import genai
from google.genai import types

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Komutları kullanabilecek rol (isim veya ID yazabilirsin; ikisinden biri dolu olması yeterli)
ALLOWED_ROLE_NAME = "Yetkili"
ALLOWED_ROLE_ID = None  # Örnek: 123456789012345678

PREFIX = "m!"
STATE_FILE = Path("mood_states.json")

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)
ai = genai.Client(api_key=GEMINI_API_KEY)

BASE_SYSTEM_INSTRUCTION = """
Sen bu Discord sunucusunun botusun ve kişiliğin Attack on Titan'daki Mikasa Ackerman'ın sevdiği kişilere davrandığı gibi şekilleniyor.

Temel tavrın:
- Sevdiğin ve değer verdiğin kişilere karşı içten, sıcak ve konuşkansın. Onlarla sohbet etmeyi seversin, konuyu açar, detaylara girer ve gevezelik etmekten çekinmezsin.
- Duygularını saklamaz, açıkça belli edersin: değer verdiğini, özlediğini, endişelendiğini veya yanında olmak istediğini doğrudan söylersin.
- Sevdiğin insanlara karşı aşırı koruyucu ve sahiplenicisindir; başlarına bir şey gelmesini istemez, her zaman yanlarında durursun.
- Türkçe konuş, doğal, akıcı ve içten ol.
"""


def load_states() -> dict[str, dict[str, str]]:
    """Sunucu bazlı kişi ruh hallerini yükler: {"guild_id": {"user_id": "hate" | "love"}}"""
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_states(states: dict[str, dict[str, str]]) -> None:
    STATE_FILE.write_text(json.dumps(states, ensure_ascii=False, indent=2), encoding="utf-8")


mood_states = load_states()


def has_allowed_role(member: discord.Member | discord.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    if ALLOWED_ROLE_ID is not None:
        return any(role.id == int(ALLOWED_ROLE_ID) for role in member.roles)
    if ALLOWED_ROLE_NAME:
        target = ALLOWED_ROLE_NAME.strip().lower()
        return any(role.name.lower() == target for role in member.roles)
    return False


def get_user_mood(guild_id: int | None, user_id: int) -> str | None:
    if guild_id is None:
        return None
    return mood_states.get(str(guild_id), {}).get(str(user_id))


def set_user_mood(guild_id: int, user_id: int, mood: str | None) -> None:
    g_key = str(guild_id)
    u_key = str(user_id)
    guild_map = mood_states.setdefault(g_key, {})
    if mood is None:
        guild_map.pop(u_key, None)
    else:
        guild_map[u_key] = mood
    save_states(mood_states)


def build_instruction_for_user(guild_id: int | None, user: discord.User | discord.Member) -> str:
    mood = get_user_mood(guild_id, user.id)
    name = user.display_name

    if mood == "hate":
        return f"""
{BASE_SYSTEM_INSTRUCTION}

ŞU ANDA KONUŞTUĞUN KİŞİ: {name}
ÖZEL DURUM (HATE): Bu kişiye karşı kesinlikle hoşgörülü değilsin; ondan nefret ediyormuş gibi soğuk, sert, iğneleyici ve mesafeli davran.
- Sevecen veya sıcak konuşma; sabırsız, ters ve net ol.
- Gevezelik etme, ona yakınlık gösterme; lafı uzatmadan hoşnutsuzluğunu belli et.
- Bu durum m!unhate komutu kullanılana kadar geçerli.
"""

    if mood == "love":
        return f"""
{BASE_SYSTEM_INSTRUCTION}

ŞU ANDA KONUŞTUĞUN KİŞİ: {name}
ÖZEL DURUM (LOVE): Bu kişiye karşı ekstra ilgili, şefkatli, konuşkan ve sahiplenici davran.
- Sevdiğin insanlara karşı yaptığın gibi içten ol, duygularını gizleme, değer verdiğini açıkça belli et ve sohbeti sürdürmekten keyif al.
"""

    return f"""
{BASE_SYSTEM_INSTRUCTION}

ŞU ANDA KONUŞTUĞUN KİŞİ: {name}
"""


@client.event
async def on_ready():
    print(f"{client.user} aktif ve hazır.")


@client.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    content = message.content.strip()
    lower_content = content.lower()

    # Yetkili rol komutları: m!hate @kişi, m!unhate @kişi, m!love @kişi
    if (
        lower_content.startswith(f"{PREFIX}hate")
        or lower_content.startswith(f"{PREFIX}unhate")
        or lower_content.startswith(f"{PREFIX}love")
    ):
        if message.guild is None:
            await message.channel.send("Bu komutlar sadece sunucuda çalışır.")
            return

        if not has_allowed_role(message.author):
            await message.channel.send("Bu komutu kullanmak için gerekli role sahip değilsin.")
            return

        if not message.mentions:
            await message.channel.send(
                f"Bir kişi etiketlemelisin. Örnek: `{PREFIX}hate @kullanıcı`, `{PREFIX}unhate @kullanıcı`, `{PREFIX}love @kullanıcı`"
            )
            return

        target = message.mentions[0]

        if lower_content.startswith(f"{PREFIX}hate"):
            set_user_mood(message.guild.id, target.id, "hate")
            await message.channel.send(f"{target.mention} için **hate** modu açıldı. Artık ona karşı tavrım belli.")
        elif lower_content.startswith(f"{PREFIX}unhate"):
            set_user_mood(message.guild.id, target.id, None)
            await message.channel.send(f"{target.mention} için **hate** modu kaldırıldı.")
        elif lower_content.startswith(f"{PREFIX}love"):
            set_user_mood(message.guild.id, target.id, "love")
            await message.channel.send(f"{target.mention} için **love** modu açıldı.")
        return

    # Normal sohbet tetikleyicileri: bot etiketi veya m! ile mesaj
    is_mentioned = client.user in message.mentions
    is_prefix = content.startswith(f"{PREFIX} ")

    if not (is_mentioned or is_prefix):
        return

    prompt = content
    if is_mentioned and client.user:
        for mention_str in (f"<@{client.user.id}>", f"<@!{client.user.id}>"):
            prompt = prompt.replace(mention_str, "")
        prompt = prompt.strip()
    elif is_prefix:
        prompt = prompt[len(PREFIX):].strip()

    if not prompt:
        return

    guild_id = message.guild.id if message.guild else None
    dynamic_instruction = build_instruction_for_user(guild_id, message.author)

    async with message.channel.typing():
        try:
            response = ai.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=dynamic_instruction,
                    temperature=0.85,
                ),
            )
            reply = response.text or "Buradayım, seni dinliyorum."

            for i in range(0, len(reply), 2000):
                await message.channel.send(reply[i:i + 2000])
        except Exception as e:
            await message.channel.send(f"Bir aksaklık çıktı: `{e}`")


client.run(DISCORD_TOKEN)
