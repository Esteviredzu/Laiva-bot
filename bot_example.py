from laiva_core import LaivaBot
import random
import requests

bot = LaivaBot(
    imap_server="stupidsitec.mooo.com", #change if u need
    smtp_server="stupidsitec.mooo.com",
    email_user="YOUR_EMAIL_HERE",
    email_pass="YOUR_ACCOUNT_PASSWORD_HERE" #or use env
)



@bot.message_handler(command="/say")
def handle_say(instance, sender, args):
    if args:
        instance.send_message(sender, f"Вы сказали: {args}")
    else:
        instance.send_message(sender, "Используйте: /say <ваш текст>")

@bot.message_handler(command="/rand")
def handle_rand(instance, sender, args):
    res = random.randint(1, 100)
    instance.send_message(sender, f"Твоё число: {res}")


@bot.message_handler()
def handle_unknown(instance, sender, full_text):
    instance.send_message(sender, f"Я не знаю команды '{full_text}'. Напиши /say привет")

@bot.message_handler(command="/weather")
def handle_weather(instance, sender, args):
    if not args:
        instance.send_message(sender, "Напиши город, например: /weather Moscow")
        return

    city = args.strip()
    try:
        url = f"https://wttr.in/{city}?format=4&T&M"
        
        headers = {
            'Accept-Language': 'ru',
            'User-Agent': 'Mozilla/5.0'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        
        response.encoding = 'utf-8'
        
        if response.status_code == 200:
            weather_data = response.text.strip()
            instance.send_message(sender, f"🌡 Погода: {weather_data}")
        else:
            instance.send_message(sender, f"❌ Город '{city}' не найден.")
            
    except Exception as e:
        print(f"Ошибка погоды: {e}")
        instance.send_message(sender, "⚠️ Сервис погоды чихает. Попробуй позже.")

        
if __name__ == "__main__":
    bot.run()
