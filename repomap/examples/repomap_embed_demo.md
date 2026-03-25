# RepoMap Export

## Stats
- target_root: D:\All_Programs\embed_code_demo\code
- source_dir: D:\All_Programs\embed_code_demo\code\src
- files_total: 133
- chat_files: 1
- other_files: 132
- elapsed_sec: 1.229
- map_chars: 3485
- map_lines: 196
- map_tokens_est: 871

## RepoMap

```text

src\bsp\bm3803\bm3803Timer.c:
⋮
│void sz_clk_enable(void)
⋮
│void szos_sysclk_init(UINT32 clk_frequence, UINT32 ticks_per_sec)
⋮

src\bsp\bm3803\sysLib.c:
⋮
│void szos_hw_init(void)
⋮

src\drv\uart\bm3803\v8UartDrv.c:
⋮
│void SerialBaud(int ch,int baudrate)
⋮

src\kernel\arch\bm3803\ext\excArchLib1.c:
⋮
│void szos_exc_vec_init(void)
⋮

src\kernel\arch\bm3803\ext\fppArchLib.c:
⋮
│void szos_fpp_enable (void);
│
⋮
│void szos_fpp_arch_init(void)
⋮
│void szos_fpp_arch_task_create_init(FP_CONTEXT * pFpContext)
⋮

src\kernel\arch\bm3803\ext\intArchLib1.c:
⋮
│extern FUNCPTR * szos_itp_vecbase_get(void);
│
⋮
│STATUS szos_itp_vec_set(UINT offset, VOIDFUNCPTR function)
⋮

src\kernel\arch\bm3803\intArchLib0.c:
⋮
│STATUS szos_itp_connect(UINT vector, VOIDFUNCPTR routine,
⋮
│VOID szos_itp_vecbase_set(VOIDFUNCPTR * baseAddr)
⋮

src\kernel\core\int\at697\itp_connect.c:
⋮
│STATUS szos_itp_connect(UINT vector, VOIDFUNCPTR routine,
│                        INT parameter);
│STATUS szos_itp_vec_set(UINT offset, VOIDFUNCPTR function);
│
│VOID szos_itp_vecbase_set(VOIDFUNCPTR * baseAddr);
│VOID	szos_score_intstackset (schar *pBotStack);
│
│void szos_exc_window_init(void);
⋮
│STATUS itp_connect(UINT vec_number, VOIDFUNCPTR routine,INT parameter)
⋮
│VOID szos_itp_init(unsigned int tbr, unsigned int isr_stack)
⋮

src\kernel\core\tick\szos_clk_tickannounce.c:
⋮
│void szos_clk_tickannounce (void)
⋮

src\kernel\core\tsk\basic_mem_init.c:
⋮
│TCB rootTCB __attribute__((aligned(8)));
│
⋮
│void szos_mem_basic(void)
⋮

src\kernel\core\tsk\excLib1.c:
⋮
│void szos_exc_task (void);
⋮
│STATUS szos_exc_init (void)
⋮
│void szos_exc_task (void)
⋮

src\kernel\core\tsk\szos_knlq_dowork.c:
⋮
│void szos_knlq_dowork (void)
⋮

src\kernel\core\tsk\szos_knlq_init.c:
⋮
│void szos_knlq_init (void)
⋮

src\kernel\core\tsk\szos_knlq_panic.c:
⋮
│void szos_knlq_panic (void)
⋮

src\kernel\core\tsk\szos_score_resume.c:
⋮
│void szos_score_resume
│(
│    FAST TCB *pTcb
⋮

src\kernel\core\tsk\szos_score_spawn.c:
⋮
│void szos_score_spawn
│(
│    FAST TCB *pTcb
⋮

src\service\yc\yc-3803.c:
⋮
│UINT stack_used ( schar* stackBase, schar* stackEnd, FAST schar stack_filling, UINT step )
⋮
│UINT get_intStack_usedSize ( void )
⋮
│UINT get_tskStack ( UINT tid )
⋮
│UINT get_knlq_index(void)
⋮
│inline VOID Sys_health_add ( void )
⋮
│int yc_get_key(UINT type, UINT index)
⋮

src\service\yc\yc-695.c:
⋮
│#ifdef YC_ENABLE
│#include "service/yc_info/yc.h"
│#if ( CPU_FAMILY == SPARC_V7 )
│
⋮
│#ifdef ENABLE_YC_STACK_CHECK
⋮
│UINT stack_used ( schar* stackBase, schar* stackEnd, FAST schar stack_filling, UINT step )
⋮
│#ifdef ENABLE_YC_STACK_INT
⋮
│UINT get_intStack_usedSize ( void )
⋮
│VOID Sys_health_add ( VOID )
⋮

src\service\yc\yc.c:
⋮
│UINT stack_used ( schar* stackBase, schar* stackEnd, FAST schar stack_filling, UINT step )
⋮
│UINT get_intStack_usedSize ( void )
⋮
│UINT get_tskStack ( UINT tid )
⋮
│UINT get_knlq_index(void)
⋮
│inline VOID Sys_health_add ( void )
⋮
│int yc_get_key(UINT type, UINT index)
⋮

src\util\dllInit.c:
⋮
│STATUS szos_dll_init
│(
│    FAST DL_LIST *pList
⋮

src\util\dllInsert.c:
⋮
│void szos_dll_insert
│(
│    FAST DL_LIST *pList,
│    FAST DL_NODE *pPrev,
│    FAST DL_NODE *pNode
⋮

src\util\szos_dfifo_put.c:
⋮
│void szos_dfifo_put
│(
│    Q_FIFO_HEAD *pQFifoHead,
│    Q_FIFO_NODE *pQFifoNode,
│    ULONG        key
⋮

src\util\szos_dpri_put.c:
⋮
│void szos_dpri_put
│(
│    FAST Q_PRI_HEAD  *pQPriHead,
│    FAST Q_PRI_NODE  *pQPriNode,
│    FAST unsigned long long    key
⋮

```
