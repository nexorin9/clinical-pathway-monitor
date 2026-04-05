"""
CLI monitor 命令

实现：Task #16
启动实时监控模式：加载适配器+ETL管线+状态机，持续处理事件流并实时输出彩色预警到终端，支持 Ctrl+C 优雅退出
"""
import click

from .monitor_session import create_monitor_session


@click.command("monitor")
@click.option("--interval", type=int, default=30, help="轮询间隔（秒）")
@click.option("--dry-run", is_flag=True, help="仅使用模拟数据，不连接真实 HIS")
@click.pass_context
def monitor(ctx, interval, dry_run):
    """
    启动实时监控模式

    加载适配器+ETL管线+状态机，持续处理事件流并实时输出彩色预警到终端。
    支持 Ctrl+C 优雅退出。

    示例:
        python cli.py monitor
        python cli.py monitor --dry-run --interval 10
        python cli.py --mock monitor --interval 30
    """
    verbose = ctx.obj.get("verbose", False)

    try:
        # 创建并初始化监控会话
        session = create_monitor_session(
            poll_interval=interval,
            dry_run=dry_run or ctx.obj.get("mock", False),
            verbose=verbose,
        )

        # 运行监控会话（阻塞直到 Ctrl+C 或收到停止信号）
        session.run()

    except KeyboardInterrupt:
        click.echo("\n接收到中断信号，正在退出...")
    except Exception as e:
        click.echo(f"监控会话异常: {e}", err=True)
        raise
