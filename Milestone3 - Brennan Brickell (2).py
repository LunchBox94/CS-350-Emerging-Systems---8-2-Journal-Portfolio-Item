# Milestone3.py - CS 350 Milestone Three
# Display a message in Morse code using Red (dot) and Blue (dash) LEDs.
# Toggle between "SOS" and "OK" when the button is pressed (state machine).

## Brennan Brickell / 02/02/2026

from gpiozero import Button, LED
from statemachine import StateMachine, State
from time import sleep
import board
import digitalio
import adafruit_character_lcd.character_lcd as characterlcd
from threading import Thread, Event

DEBUG = True  # Set to True to see what's happening behind the scenes

# ---- LCD Display Manager ----
class ManagedDisplay:
    def __init__(self):
        # Setting up the pins for the LCD (yes, it's a lot, but that's how Adafruit does it)
        self.lcd_rs = digitalio.DigitalInOut(board.D17)
        self.lcd_en = digitalio.DigitalInOut(board.D27)
        self.lcd_d4 = digitalio.DigitalInOut(board.D5)
        self.lcd_d5 = digitalio.DigitalInOut(board.D6)
        self.lcd_d6 = digitalio.DigitalInOut(board.D13)
        self.lcd_d7 = digitalio.DigitalInOut(board.D26)

        self.lcd_columns = 16
        self.lcd_rows = 2

        self.lcd = characterlcd.Character_LCD_Mono(
            self.lcd_rs, self.lcd_en,
            self.lcd_d4, self.lcd_d5, self.lcd_d6, self.lcd_d7,
            self.lcd_columns, self.lcd_rows
        )
        self.lcd.clear()  # Start fresh

    def cleanupDisplay(self):
        # Clear LCD and free pins when exiting, because we like being neat
        try:
            self.lcd.clear()
        except Exception:
            pass

        for pin in (self.lcd_rs, self.lcd_en, self.lcd_d4, self.lcd_d5, self.lcd_d6, self.lcd_d7):
            try:
                pin.deinit()
            except Exception:
                pass

    def updateScreen(self, message: str):
        # Display the message on screen, overwriting the old one
        self.lcd.clear()
        self.lcd.message = message
        if DEBUG:
            print(f"* LCD updated: {message}")

# ---- Morse Code State Machine ----
class CWMachine(StateMachine):
    """
    Controls LEDs for Morse code with a button to swap messages.
    Red = DOT, Blue = DASH, just like the instructor said.
    """

    # GPIO LED setup
    redLight = LED(18)
    blueLight = LED(23)

    # Messages we toggle between
    message1 = "SOS"
    message2 = "OK"
    activeMessage = message1  # start with SOS

    # Thread-safe event to know when the button has been pressed
    toggleEvent = Event()

    # States
    off = State(initial=True)
    dot = State()
    dash = State()
    dotDashPause = State()
    letterPause = State()
    wordPause = State()

    # LCD
    screen = ManagedDisplay()

    # Morse dictionary
    morseDict = {
        "A": ".-", "B": "-...", "C": "-.-.", "D": "-..",
        "E": ".", "F": "..-.", "G": "--.", "H": "....",
        "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
        "M": "--", "N": "-.", "O": "---", "P": ".--.",
        "Q": "--.-", "R": ".-.", "S": "...", "T": "-",
        "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
        "Y": "-.--", "Z": "--..",
        "0": "-----", "1": ".----", "2": "..---", "3": "...--",
        "4": "....-", "5": ".....", "6": "-....", "7": "--...",
        "8": "---..", "9": "----.",
    }

    # ---- Transitions ----
    doDot = off.to(dot)
    doDash = off.to(dash)
    doDDP = off.to(dotDashPause)
    doLP = off.to(letterPause)
    doWP = off.to(wordPause)

    goOff = (
        dot.to(off)
        | dash.to(off)
        | dotDashPause.to(off)
        | letterPause.to(off)
        | wordPause.to(off)
    )

    # ---- State actions ----
    def on_enter_dot(self):
        # DOT blink: quick 500ms red flash
        self.redLight.blink(on_time=0.5, off_time=0, n=1, background=False)
        self.redLight.off()
        if DEBUG:
            print("* DOT (red LED 500ms)")
        self.goOff()

    def on_enter_dash(self):
        # DASH blink: long 1500ms blue flash
        self.blueLight.blink(on_time=1.5, off_time=0, n=1, background=False)
        self.blueLight.off()
        if DEBUG:
            print("* DASH (blue LED 1500ms)")
        self.goOff()

    def on_enter_dotDashPause(self):
        sleep(0.25)  # small gap between symbols
        if DEBUG:
            print("* Symbol gap 250ms")
        self.goOff()

    def on_enter_letterPause(self):
        sleep(0.75)  # between letters
        if DEBUG:
            print("* Letter gap 750ms")
        self.goOff()

    def on_enter_wordPause(self):
        sleep(3.0)  # big pause between words
        if DEBUG:
            print("* Word gap 3000ms")
        self.goOff()

    # ---- Button handling ----
    def processButton(self):
        if DEBUG:
            print("*** Button pressed, queued for toggle")
        self.toggleEvent.set()

    # ---- Thread runner ----
    def run(self):
        Thread(target=self.transmit, daemon=True).start()

    # ---- Transmit loop ----
    def transmit(self):
        lastShown = None
        while True:
            # Update LCD only if message changed
            if self.activeMessage != lastShown:
                self.screen.updateScreen(f"Sending:\n{self.activeMessage}")
                lastShown = self.activeMessage

            wordList = self.activeMessage.split()
            for w_i, word in enumerate(wordList):
                for c_i, char in enumerate(word):
                    morse = self.morseDict.get(char.upper())
                    if not morse:
                        continue
                    for s_i, sym in enumerate(morse):
                        if sym == ".":
                            self.doDot()
                        elif sym == "-":
                            self.doDash()
                        if s_i < len(morse) - 1:
                            self.doDDP()
                    if c_i < len(word) - 1:
                        self.doLP()
                if w_i < len(wordList) - 1:
                    self.doWP()

            # Swap messages AFTER finishing a full message
            if self.toggleEvent.is_set():
                self.activeMessage = self.message2 if self.activeMessage == self.message1 else self.message1
                self.toggleEvent.clear()
                if DEBUG:
                    print("* Message swapped, toggled by button")

        # ---- Cleanup LEDs and LCD when exiting ----
        self.redLight.off()
        self.blueLight.off()
        self.redLight.close()
        self.blueLight.close()
        self.screen.cleanupDisplay()


# ---- Main program ----
cwMachine = CWMachine()
cwMachine.run()

# Button setup
greenButton = Button(24, bounce_time=0.1)
greenButton.when_pressed = cwMachine.processButton

# Keep program alive
try:
    while True:
        if DEBUG:
            print("Program looping, LEDs transmitting...")
        sleep(20)

except KeyboardInterrupt:
    print("Cleaning up. Exiting...")
    cwMachine.endTransmission = True
    sleep(1)
