; Example 1: Counting Loop
; Counts R0 from 1 up to 10 and stores final count in RAM[50]

        LOAD R0, #0        ; R0 = loop counter = 0
        LOAD R1, #10       ; R1 = upper limit = 10

loop:   ADD R0, #1         ; R0 = R0 + 1
        STORE R0, 50       ; Save current count to RAM[50]
        CMP R0, R1         ; Compare R0 with 10
        JLT loop           ; If R0 < 10, keep counting

        LOAD AC, R0        ; Move final count to AC
        HALT
