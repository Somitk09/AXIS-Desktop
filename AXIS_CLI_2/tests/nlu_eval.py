"""Held-out accuracy check for the NLU. NOT part of the seeds, so it measures generalization.

Run:  python3 tests/nlu_eval.py          (prints accuracy and a threshold table)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nlu.intents import INTENTS, cue_bonus
from nlu.model import Model

HELD_OUT = [
    ("create_project", "I'd like to set up a new project for my 3d printer"),
    ("create_project", "begin a project called garden monitor"),
    ("create_project", "new project please, call it rover"),
    ("new_file", "I need a python file called motor control"),
    ("new_file", "can you create a pdf for me"),
    ("new_file", "generate a word doc for the design review"),
    ("new_file", "create a text file called todo"),
    ("new_file", "give me a markdown notes file"),
    ("new_file", "set up a new arduino sketch for the blink test"),
    ("new_folder", "I want a folder for the raw photos"),
    ("new_folder", "create a directory called firmware backups"),
    ("new_folder", "make me a new folder named cad"),
    ("find_file", "find me my python file"),
    ("find_file", "where did I put the wiring pdf"),
    ("find_file", "locate the folder called images"),
    ("find_file", "I can't find my servo notes anywhere"),
    ("list_projects", "what are all my projects"),
    ("list_projects", "show me everything I'm working on"),
    ("list_projects", "list my projects"),
    ("show_project", "how's the lamp project coming along"),
    ("show_project", "give me an overview of the multitool project"),
    ("show_project", "what's the status of the rover project"),
    ("open_project", "let's switch over to the rover project"),
    ("open_project", "I want to work on the multitool project"),
    ("open_project", "make multitool the current project"),
    ("log_work", "I worked for two hours on the enclosure"),
    ("log_work", "log 20 minutes of soldering"),
    ("log_work", "add 1.5 hours for testing the pcb"),
    ("add_component", "add a raspberry pi to my parts"),
    ("add_component", "the build includes a stepper motor and a driver board"),
    ("add_component", "put a 12v battery in the components list"),
    ("web_search", "can you look up pid tuning for motors"),
    ("web_search", "search online for arduino i2c scanner"),
    ("web_search", "google esp32 camera modules"),
    ("research", "I want a full report on lipo battery safety"),
    ("research", "research mqtt brokers and save the results"),
    ("research", "do some research on ros2 and write it up"),
    ("summarize_url", "give me a summary of this article https://example.com/post"),
    ("summarize_url", "can you read this page and tell me what it says https://news.site/story"),
    ("summarize_url", "tldr this website"),
    ("calc", "what is 144 divided by 12"),
    ("calc", "how much is 25 percent of 80"),
    ("calc", "calculate the square root of 81"),
    ("calc", "what's nine times seven"),
    ("solve", "solve x plus 5 equals 12"),
    ("solve", "figure out x when 4x minus 8 equals 0"),
    ("graph", "plot x squared from -3 to 3"),
    ("graph", "can you draw the graph of cosine of x"),
    ("graph", "show me what x cubed looks like"),
    ("time", "what's the time"),
    ("time", "tell me what time it is right now"),
    ("date", "what's today's date"),
    ("date", "which day is it today"),
    ("weather", "what's the weather like outside"),
    ("weather", "is it cold out there"),
    ("help", "what can I ask you to do"),
    ("help", "show me the commands"),
    ("add_todo", "remind me to print the enclosure tomorrow"),
    ("add_todo", "put test the buzzer on my to-do list"),
    ("add_todo", "remind me to call mom"),
    ("add_todo", "I need to remember to charge the battery pack"),
    ("list_todos", "show me my to-do list"),
    ("list_todos", "what do I still need to do"),
    ("list_todos", "what tasks are due this week"),
    ("complete_todo", "I finished soldering the connectors"),
    ("complete_todo", "mark calibrate the sensor as done"),
    ("complete_todo", "cross off the readme task"),
    ("exit", "that's all for today, goodbye"),
    ("exit", "I'm finished, shut yourself down"),
    ("open_app", "can you open up spotify for me"),
    ("open_app", "start the arduino ide"),
    ("close_app", "close the spotify app"),
    ("close_app", "quit firefox"),
]

# Things AXIS can't do: a good model should NOT be confident about these.
OUT_OF_SCOPE = [
    "tell me a joke", "sing me a song", "what is the meaning of life", "who won the game last night",
    "how tall is mount everest", "order me a pizza", "translate hello into french", "what's your favorite color",
    "write a poem about the ocean", "book a flight to tokyo", "play some jazz music",
]


# Written AFTER the model and thresholds were tuned on HELD_OUT, and never used to tune anything.
FRESH = [
    ("create_project", "I've got an idea for a smart doorbell, start a project for it"),
    ("create_project", "open up a new project named bike computer"),
    ("new_file", "I want a python script for reading the sensor"),
    ("new_file", "make me a quick word document"),
    ("new_folder", "make a folder for the pcb layouts"),
    ("new_folder", "create a directory named exports"),
    ("find_file", "where's that spreadsheet I made last week"),
    ("find_file", "find the folder with my cad files"),
    ("list_projects", "which projects have I got"),
    ("list_projects", "give me a rundown of all my projects"),
    ("show_project", "what's happening with the doorbell project"),
    ("show_project", "tell me where the bike computer project stands"),
    ("open_project", "let's get back to the doorbell project"),
    ("open_project", "set bike computer as my active project"),
    ("log_work", "I spent about 3 hours on the housing"),
    ("log_work", "log forty five minutes on the pcb"),
    ("add_component", "also add a buzzer and a button"),
    ("add_component", "the doorbell needs a camera module and a speaker"),
    ("web_search", "search for how to calibrate a load cell"),
    ("web_search", "look up the pinout of the esp32 devkit"),
    ("research", "research capacitive touch sensing and save a report"),
    ("research", "can you put together a write up on solar tracking with sources"),
    ("summarize_url", "summarize https://example.org/article for me"),
    ("summarize_url", "give me the key points of this page"),
    ("calc", "how much is 18 times 6"),
    ("calc", "what's 250 minus 75"),
    ("solve", "solve 2x plus 6 equals 20"),
    ("solve", "what's x if 3x equals 27"),
    ("graph", "plot cosine of x from -4 to 4"),
    ("graph", "graph the function x squared plus 2"),
    ("time", "what time do you have"),
    ("time", "got the time?"),
    ("date", "what is the date"),
    ("date", "what day is today"),
    ("weather", "how's it looking outside weather wise"),
    ("weather", "is it going to be nice out"),
    ("help", "what are you able to do"),
    ("help", "I forgot the commands"),
    ("add_todo", "don't let me forget to email the vendor"),
    ("add_todo", "add flash the firmware to my todo list"),
    ("list_todos", "what's on my plate today"),
    ("list_todos", "list my open tasks"),
    ("complete_todo", "tick off ordering the servos"),
    ("complete_todo", "done with the wiring harness"),
    ("exit", "that's enough for now, shut down"),
    ("exit", "ok I'm done, bye"),
    ("open_app", "please launch visual studio code"),
    ("open_app", "open the terminal"),
    ("close_app", "close vlc"),
    ("close_app", "exit the arduino ide"),
]
FRESH_OOS = ["what's the capital of france", "tell me something interesting", "turn on the living room lights",
             "how do I bake bread", "who is the president", "what should I eat for dinner", "call my brother",
             "play the next song"]


def seeds():
    return [(p, i.name) for i in INTENTS for p in i.seeds]


def evaluate(model=None, verbose=True, data=None, oos_list=None, title="Held-out (dev) set"):
    model = model or Model(seeds(), cues=cue_bonus)
    data = HELD_OUT if data is None else data
    oos_list = OUT_OF_SCOPE if oos_list is None else oos_list
    rows = []
    for gold, phrase in data:
        ranked = model.rank(phrase)
        top = ranked[0]
        rows.append((phrase, gold, top[0], top[2]))
    oos = [(p, model.rank(p)[0]) for p in oos_list]
    acc = sum(1 for _, g, p, _ in rows if g == p) / len(rows)
    if verbose:
        print(f"== {title} ==")
        print(f"Top-1 accuracy: {acc:.1%}  ({sum(1 for _, g, p, _ in rows if g == p)}/{len(rows)})\n")
        print(f"{'threshold':>9} | {'handled':>8} | {'precision of handled':>20} | out-of-scope wrongly handled")
        for t in (0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.85, 0.90):
            handled = [r for r in rows if r[3] >= t]
            right = sum(1 for r in handled if r[1] == r[2])
            fp = sum(1 for _, top in oos if top[2] >= t)
            prec = f"{right / len(handled):.1%}" if handled else "n/a"
            print(f"{t:>9.2f} | {len(handled) / len(rows):>8.0%} | {prec:>20} | {fp}/{len(oos)}")
        print("\nMisses (gold -> predicted @confidence):")
        for phrase, gold, pred, conf in rows:
            if gold != pred:
                print(f"  {phrase!r}: {gold} -> {pred} @ {conf:.0%}")
        print("\nOut-of-scope confidence (want low):")
        for phrase, top in oos:
            print(f"  {phrase!r}: {top[0]} @ {top[2]:.0%}")
    return acc, rows, oos


def band_report(rows, lo, hi):
    band = [r for r in rows if lo <= r[3] < hi]
    ok = sum(1 for r in band if r[1] == r[2])
    return f"{len(band)} phrases, top guess right {ok}/{len(band)}" if band else "none"


if __name__ == "__main__":
    evaluate()
    print("\n" + "=" * 70 + "\n")
    _, fresh_rows, _ = evaluate(data=FRESH, oos_list=FRESH_OOS, title="FRESH test set (never tuned on)")
    for name, rows in (("dev", evaluate(verbose=False)[1]), ("fresh", fresh_rows)):
        print(f"\n[{name}] by confidence band:")
        from nlu.engine import ASK, AUTO
        for lo, hi, label in ((AUTO, 1.01, "auto-run"), (ASK, AUTO, "ask first"), (0.0, ASK, "options/unknown")):
            print(f"   {lo:.2f}-{min(hi, 1):.2f} ({label}): {band_report(rows, lo, hi)}")


# Written AFTER the cue patterns and seeds were finalized; never used to change anything: an honest blind check.
BLIND_TODO = [
    ("add_todo", "remind me to renew the domain name next month"),
    ("add_todo", "put re-solder the antenna on my list of tasks"),
    ("add_todo", "I have to remember to submit the expense report"),
    ("list_todos", "show me everything that's overdue"),
    ("list_todos", "what tasks do I have open"),
    ("list_todos", "show my todos for today"),
    ("complete_todo", "I wrapped up the cad model"),
    ("complete_todo", "mark the bom review as complete"),
    ("complete_todo", "the antenna soldering is finished"),
]
