# weather_station/sensors.py

def handle_weather(user_input):
    command_key = user_input.split()[0]  # First word of input

    if user_input.startswith("weather") and not user_input.startswith("weather "):
        return allWeather(user_input)


    elif command_key in commandsList:
        return commandsList[command_key](user_input)

    else:
        print("Unknown project command. Try again.")
        return "unknown"

def allWeather(user_input):
    # collect all weather
    # return all weather
    return "weather"

def current_temp(user_input):
    return "temp"

def current_humidity(user_input):
    return "humidity"

def current_wind(user_input):
    return "wind"

def current_pressure(user_input):
    return "pressure"

def current_rain(user_input):
   return "rain"

def current_sun(user_input):
    return "sun"

commandsList = {
    "weather": allWeather,
    "temp": current_temp,
    "humidity": current_humidity,
    "wind": current_wind,
    "pressure": current_pressure,
    "rain": current_rain,
    "sun": current_sun,
}