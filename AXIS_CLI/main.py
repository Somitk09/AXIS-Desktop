from core.parser import handle_input
from core.commands import greet_user
from core.logger import *
from core.executor import *

def main():
    boot_log()
    username = "Somit Kumar"
    userin = ""
    while userin != username:
        userin = input("AXIS: What is your name?\n>>> ")
        if userin != username:
            print("AXIS: Incorrect. Try Again.")
            log_event(userin,"AXIS: Incorrect. Try Again.")

    print("AXIS: " + greet_user(0))
    log_event("Somit Kumar", greet_user(0))
    scan_apps()

    while True:
        user_input = input(">>> ").strip()

        if not user_input:
            continue

        result = handle_input(user_input)
        log_event(user_input, result)

        print("AXIS: " + result)

        if result == "Shutting down...":
            exit_log()
            break

if __name__ == "__main__":
    main()