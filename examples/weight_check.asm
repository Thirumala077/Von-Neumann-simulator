; Example 2: Weight Check
; Reads product weight from Port 0 and checks if 450 <= weight <= 550.
; Outputs ACCEPT (1) or REJECT (2) to Port 2.

        IN R0, 0           ; Read weight from sensor Port 0
        CMP R0, #450       ; Compare weight against low limit (450g)
        JLT reject         ; If weight < 450, reject

        CMP R0, #550       ; Compare weight against high limit (550g)
        JGT reject         ; If weight > 550, reject

accept: LOAD AC, #1        ; 1 = ACCEPT
        OUT AC, 2          ; Send ACCEPT to QC Output Port 2
        HALT

reject: LOAD AC, #2        ; 2 = REJECT
        OUT AC, 2          ; Send REJECT to QC Output Port 2
        HALT
