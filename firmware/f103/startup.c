#include <stdint.h>

extern uint32_t _stack, _sidata, _sdata, _edata, _sbss, _ebss;
extern int main(void);

static void halt(void) { for (;;) { } }

void reset_handler(void)
{
    const uint32_t *src = &_sidata;
    for (uint32_t *p = &_sdata; p < &_edata; ++p) *p = *src++;
    for (uint32_t *p = &_sbss; p < &_ebss; ++p) *p = 0;
    (void)main();
    halt();
}

__attribute__((used, section(".vectors")))
const uintptr_t vectors[16 + 43] = {
    [0] = (uintptr_t)&_stack,
    [1] = (uintptr_t)reset_handler,
    [2 ... 58] = (uintptr_t)halt
};

/* GCC can lower aggregate zero-initialization to memset even with
 * -ffreestanding. The target does not link the hosted C library. */
#include <stddef.h>
void *memset(void *dest, int value, size_t count)
{
    volatile unsigned char *out = dest;
    while (count--) *out++ = (unsigned char)value;
    return dest;
}
