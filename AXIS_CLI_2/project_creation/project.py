# project_creation/project.py
import os

current_project = None
project_loop = False

commands = dict()

def handle_project(user_input):
    global current_project, project_loop

    if user_input.startswith("project create ") or user_input.startswith("project create"):
        return create(user_input)

    elif user_input.startswith("project add "):
        item = user_input[len("project add "):].strip()
        return "add"
    else:
        print("Unknown project command. Try again.")
        return "unknown"


def create(user_input):
    project_name = user_input[len("project create "):].strip()
    while not project_name:
        project_name = input("AXIS: What would you like to name this project?\n")
    print(f"Creating project: {project_name}")
    os.makedirs(project_name, exist_ok=True)

    return "project"


def add(user_input):
    item = user_input[len("project add "):].strip()
    print("Re-entering project component selection:")
    enter_loop(item)
    return "project"

def done(user_input):
    print("Project setup complete.")
    return "project"




commands = {
    "create": create,
    "add": add,
    "done": done,
}