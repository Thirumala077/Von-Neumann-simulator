; Example 3: Sum of an Array
; Sums 5 integers stored in an array using register indirect [R0] addressing.
; Stores the final sum in RAM[60] and AC.

        LOAD R0, #20       ; R0 = base address of array (RAM[20])
        LOAD R1, #5        ; R1 = element count = 5
        LOAD R2, #0        ; R2 = running sum = 0

loop:   LOAD R3, [R0]      ; Load array element at address R0
        ADD R2, R3         ; sum += element
        ADD R0, #1         ; Advance pointer to next word
        SUB R1, #1         ; Decrement remaining count
        CMP R1, #0         ; Check if count == 0
        JGT loop           ; Repeat while R1 > 0

        STORE R2, 60       ; Store final sum in RAM[60]
        LOAD AC, R2        ; Also place sum in AC
        HALT

        ORG 20
arr:    DATA 12, 25, 8, 15, 40
