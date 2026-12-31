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

/* STM32F407 向量表：16 个内核异常 + 82 个外设中断（RM0090 表 61）。
 * 本骨架不使能任何中断，全部指向 halt；FPU 未启用，编译用 soft ABI。 */
__attribute__((used, section(".vectors")))
const uintptr_t vectors[16 + 82] = {
    [0] = (uintptr_t)&_stack,
    [1] = (uintptr_t)reset_handler,
    [2 ... 97] = (uintptr_t)halt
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

/* Clang 把聚合清零降为 AEABI 内存函数；自备实现，骨架不依赖编译器运行时。 */
void __aeabi_memset(void *dest, size_t count, int value) { memset(dest, value, count); }
void __aeabi_memclr(void *dest, size_t count) { memset(dest, 0, count); }
void __aeabi_memclr4(void *dest, size_t count) { memset(dest, 0, count); }
void __aeabi_memclr8(void *dest, size_t count) { memset(dest, 0, count); }
