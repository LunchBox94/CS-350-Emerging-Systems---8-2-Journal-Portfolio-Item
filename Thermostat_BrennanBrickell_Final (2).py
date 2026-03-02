#!/usr/bin/env python3
# CS 350 Final Project - Thermostat Prototype
# Brennan Brickell


import time
from datetime import datetime
from gpiozero import PWMLED, Button
import board
import busio
import serial
import adafruit_ahtx0
import digitalio
import adafruit_character_lcd.character_lcd as character_lcd


# SYSTEM SETTINGS

SETPOINT_DEFAULT = 72

# Button GPIO pins (BCM)
PIN_MODE = 24
PIN_UP   = 25
PIN_DOWN = 12

# LED GPIO pins (BCM)
PIN_RED  = 18
PIN_BLUE = 23

# UART configuration
UART_PORT = "/dev/ttyS0"
UART_BAUD = 9600

LCD_SWAP_SECONDS = 2
UART_SECONDS = 30
FADE_STEP = 0.05


def c_to_f(c):
    # Convert Celsius to Fahrenheit
    return (c * 9.0 / 5.0) + 32.0


class Thermostat:

    def __init__(self):

        # Current operating state
        self.state = "off"

        # Target temperature setpoint
        self.setpoint = SETPOINT_DEFAULT

        # LED fade variables
        self.fade = 0.0
        self.fade_dir = 1

        # LCD alternating control
        self.show_temp = True
        self.last_lcd_swap = time.time()

        # UART timing
        self.last_uart = 0.0

        # Initialize LEDs
        self.red = PWMLED(PIN_RED)
        self.blue = PWMLED(PIN_BLUE)
        self.red.off()
        self.blue.off()

        # Initialize buttons with callbacks
        self.btn_mode = Button(PIN_MODE, pull_up=True, bounce_time=0.08)
        self.btn_up   = Button(PIN_UP,   pull_up=True, bounce_time=0.08)
        self.btn_down = Button(PIN_DOWN, pull_up=True, bounce_time=0.08)

        self.btn_mode.when_pressed = self.mode_pressed
        self.btn_up.when_pressed   = self.up_pressed
        self.btn_down.when_pressed = self.down_pressed

        # Setup I2C temperature sensor
        self.i2c = busio.I2C(board.SCL, board.SDA)
        self.sensor = adafruit_ahtx0.AHTx0(self.i2c)

        # Setup UART communication
        self.uart = serial.Serial(UART_PORT, UART_BAUD, timeout=1)

        # LCD parallel wiring configuration
        self.lcd_rs = digitalio.DigitalInOut(board.D17)
        self.lcd_en = digitalio.DigitalInOut(board.D27)
        self.lcd_d4 = digitalio.DigitalInOut(board.D5)
        self.lcd_d5 = digitalio.DigitalInOut(board.D6)
        self.lcd_d6 = digitalio.DigitalInOut(board.D13)
        self.lcd_d7 = digitalio.DigitalInOut(board.D26)

        self.lcd = character_lcd.Character_LCD_Mono(
            self.lcd_rs,
            self.lcd_en,
            self.lcd_d4,
            self.lcd_d5,
            self.lcd_d6,
            self.lcd_d7,
            16, 2
        )

        # Startup message
        self.lcd.clear()
        self.lcd.message = "Thermostat\nStarting..."
        time.sleep(1)
        self.lcd.clear()

    
    # BUTTON ACTIONS
    

    def mode_pressed(self):
        # Cycle through off -> heat -> cool
        if self.state == "off":
            self.state = "heat"
        elif self.state == "heat":
            self.state = "cool"
        else:
            self.state = "off"

    def up_pressed(self):
        # Increase setpoint (max 90)
        self.setpoint = min(self.setpoint + 1, 90)

    def down_pressed(self):
        # Decrease setpoint (min 50)
        self.setpoint = max(self.setpoint - 1, 50)

   
    # TEMPERATURE + LED CONTROL
   

    def get_temp_f(self):
        return c_to_f(self.sensor.temperature)

    def step_fade(self):
        # Create smooth fade effect
        self.fade += FADE_STEP * self.fade_dir
        if self.fade >= 1.0:
            self.fade = 1.0
            self.fade_dir = -1
        elif self.fade <= 0.0:
            self.fade = 0.0
            self.fade_dir = 1
        return self.fade

    def update_leds(self, temp_f):

        tol = 0.1
        diff = temp_f - self.setpoint

        if self.state == "off":
            self.red.value = 0
            self.blue.value = 0
            return

        if self.state == "heat":
            self.blue.value = 0
            if abs(diff) <= tol:
                self.red.value = 1
            elif diff < -tol:
                self.red.value = self.step_fade()
            else:
                self.red.value = 0

        elif self.state == "cool":
            self.red.value = 0
            if abs(diff) <= tol:
                self.blue.value = 1
            elif diff > tol:
                self.blue.value = self.step_fade()
            else:
                self.blue.value = 0

   
    # LCD + UART OUTPUT
    

    def update_lcd(self, now, temp_f):

        if (time.time() - self.last_lcd_swap) >= LCD_SWAP_SECONDS:
            self.show_temp = not self.show_temp
            self.last_lcd_swap = time.time()

        line1 = now.strftime("%Y-%m-%d %H:%M")

        if self.show_temp:
            line2 = f"Temp {temp_f:0.1f}F"
        else:
            line2 = f"{self.state} SP {self.setpoint}"

        line1 = line1[:16].ljust(16)
        line2 = line2[:16].ljust(16)

        self.lcd.home()
        self.lcd.message = f"{line1}\n{line2}"

    def update_uart(self, temp_f):

        if (time.time() - self.last_uart) < UART_SECONDS:
            return

        self.last_uart = time.time()
        msg = f"{self.state},{temp_f:0.1f},{self.setpoint}\n"
        print("UART:", msg.strip())
        self.uart.write(msg.encode("utf-8"))

   
    # MAIN LOOP
   

    def run(self):
        try:
            while True:
                now = datetime.now()
                temp_f = self.get_temp_f()

                self.update_leds(temp_f)
                self.update_lcd(now, temp_f)
                self.update_uart(temp_f)

                time.sleep(0.1)

        except KeyboardInterrupt:
            pass

        finally:
            self.red.off()
            self.blue.off()
            try:
                self.lcd.clear()
            except Exception:
                pass
            try:
                self.uart.close()
            except Exception:
                pass


if __name__ == "__main__":
    Thermostat().run()
