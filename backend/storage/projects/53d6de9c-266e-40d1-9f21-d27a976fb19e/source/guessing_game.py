"""
Number Guessing Game
--------------------
The computer picks a random number between 1 and 100.
You try to guess it, and the game tells you if you're
too high, too low, or correct.
"""

import random


def play_game():
    number_to_guess = random.randint(1, 100)
    attempts = 0
    max_attempts = 7

    print("=" * 40)
    print("Welcome to the Number Guessing Game!")
    print(f"I'm thinking of a number between 1 and 100.")
    print(f"You have {max_attempts} attempts to guess it.")
    print("=" * 40)

    while attempts < max_attempts:
        guess_input = input(f"\nAttempt {attempts + 1}/{max_attempts} - Your guess: ")

        if not guess_input.isdigit():
            print("Please enter a valid whole number.")
            continue

        guess = int(guess_input)
        attempts += 1

        if guess < number_to_guess:
            print("Too low! Try again.")
        elif guess > number_to_guess:
            print("Too high! Try again.")
        else:
            print(f"\n🎉 Correct! You guessed it in {attempts} attempt(s).")
            break
    else:
        print(f"\nOut of attempts! The number was {number_to_guess}.")

    play_again = input("\nPlay again? (y/n): ").strip().lower()
    if play_again == "y":
        play_game()
    else:
        print("Thanks for playing! Goodbye.")


if __name__ == "__main__":
    play_game()
