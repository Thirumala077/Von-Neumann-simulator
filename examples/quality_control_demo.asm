; Example 4: Industrial Quality-Control Line Demo
; Reads Weight (Port 0) and Temperature (Port 1) from sensors.
; Checks: Weight in [450, 550] g AND Temperature in [18, 32] C.
; Sends ACCEPT (1) or REJECT (2) to QC Output Port 2.

        IN R0, 0           ; Read Weight from Port 0 into R0
        CMP R0, weight_min ; Compare against minimum weight (450)
        JLT reject         ; Reject if underweight

        CMP R0, weight_max ; Compare against maximum weight (550)
        JGT reject         ; Reject if overweight

        IN R1, 1           ; Read Temperature from Port 1 into R1
        CMP R1, temp_min   ; Compare against minimum temp (18 C)
        JLT reject         ; Reject if too cold

        CMP R1, temp_max   ; Compare against maximum temp (32 C)
        JGT reject         ; Reject if too hot

accept: LOAD AC, #1        ; 1 = ACCEPT
        OUT AC, 2          ; Send ACCEPT to Output Port 2
        STORE AC, result   ; Log decision to RAM
        HALT

reject: LOAD AC, #2        ; 2 = REJECT
        OUT AC, 2          ; Send REJECT to Output Port 2
        STORE AC, result   ; Log decision to RAM
        HALT

; Thresholds & result storage in RAM
        ORG 40
weight_min: DATA 450
weight_max: DATA 550
temp_min:   DATA 18
temp_max:   DATA 32
result:     DATA 0
