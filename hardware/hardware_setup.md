# Hardware setup and safety notes

## Intended physical architecture
Flask backend → authenticated ESP32 command endpoint → controller → isolated driver circuitry → six electronic locks and sensors. A separate engineered transfer mechanism may include a conveyor, motor driver, position sensors and food-safe trays.

## Required components (design-dependent)
- ESP32 development board
- Six appropriately rated electronic locks
- Door-closed and compartment-occupied sensors
- Motor driver and guarded conveyor/transfer mechanism
- Emergency-stop circuit and suitable power supply
- Flyback protection / isolation as required by lock and motor type
- Enclosure, wiring protection and food-safe removable trays

## Safety requirements
1. Do not connect locks or motors directly to ESP32 GPIO pins.
2. Use correctly rated isolated driver circuits and power supplies.
3. Provide emergency stop, current/thermal protection and mechanical guarding.
4. Prevent motion while a person can access the transfer mechanism.
5. Verify door/position sensors and fail safely on sensor disagreement.
6. Bench-test without food and with actuators disconnected first.
7. Have a qualified supervisor review wiring and mechanical design.
8. The included firmware is safe status-only starter code; it does not actuate real hardware.

The Flask project currently uses **locker simulation**. Physical food transfer and locking are not implemented or certified by this starter ZIP.
