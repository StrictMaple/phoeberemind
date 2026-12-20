import ctypes
import os
import shutil
import subprocess
import sys
import time


def wait_for_process_exit(pid, timeout=180):
    """等待主程式結束，避免仍載入中的 EXE 被覆蓋。"""
    if os.name != "nt" or not pid:
        time.sleep(3)
        return

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    SYNCHRONIZE = 0x00100000
    WAIT_OBJECT_0 = 0x00000000
    WAIT_TIMEOUT = 0x00000102

    handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
    if not handle:
        # 主程式可能已經先行結束
        time.sleep(1)
        return

    try:
        result = kernel32.WaitForSingleObject(handle, int(timeout * 1000))
        if result == WAIT_TIMEOUT:
            raise TimeoutError("等待菲比提醒關閉逾時，更新已取消。")
        if result != WAIT_OBJECT_0:
            raise OSError("無法確認菲比提醒是否已關閉。")
    finally:
        kernel32.CloseHandle(handle)


def replace_executable(old_exe, new_exe):
    """先在安裝目錄建立完整暫存檔，再以原子替換方式更新。"""
    install_dir = os.path.dirname(old_exe)
    staging_exe = os.path.join(
        install_dir,
        f".PhoebeReminder_update_{os.getpid()}.exe"
    )
    backup_exe = old_exe + ".old"

    if not os.path.isfile(new_exe):
        raise FileNotFoundError(f"找不到下載的新版本：{new_exe}")
    if os.path.getsize(new_exe) <= 1024 * 1024:
        raise RuntimeError("下載的新版本檔案大小異常，已取消更新。")

    shutil.copy2(new_exe, staging_exe)
    if os.path.getsize(staging_exe) != os.path.getsize(new_exe):
        raise IOError("新版本複製不完整，已取消更新。")

    # 保留舊版備份；若新版無法啟動，可供復原。
    if os.path.exists(backup_exe):
        os.remove(backup_exe)

    if os.path.exists(old_exe):
        os.replace(old_exe, backup_exe)

    try:
        os.replace(staging_exe, old_exe)
    except Exception:
        if os.path.exists(backup_exe):
            os.replace(backup_exe, old_exe)
        raise

    return backup_exe


def main():
    if len(sys.argv) < 4:
        return 2

    old_exe = os.path.abspath(sys.argv[1])
    new_exe = os.path.abspath(sys.argv[2])
    try:
        parent_pid = int(sys.argv[3])
    except (TypeError, ValueError):
        parent_pid = 0

    try:
        wait_for_process_exit(parent_pid)
        backup_exe = replace_executable(old_exe, new_exe)

        # 從原安裝路徑啟動新版，工作目錄也維持原位置。
        subprocess.Popen(
            [old_exe],
            cwd=os.path.dirname(old_exe),
            close_fds=True
        )

        # 暫存下載檔可刪除；.old 備份保留，避免新版啟動異常時無法復原。
        try:
            os.remove(new_exe)
        except OSError:
            pass

        return 0

    except Exception as exc:
        # 若替換或啟動失敗，盡可能還原舊版。
        backup_exe = old_exe + ".old"
        try:
            if os.path.isfile(backup_exe):
                if os.path.exists(old_exe):
                    os.remove(old_exe)
                os.replace(backup_exe, old_exe)
                subprocess.Popen(
                    [old_exe],
                    cwd=os.path.dirname(old_exe),
                    close_fds=True
                )
        except Exception:
            pass

        # 更新錯誤寫入安裝目錄，方便排查。
        try:
            with open(
                os.path.join(os.path.dirname(old_exe), "update_error.txt"),
                "w",
                encoding="utf-8"
            ) as f:
                f.write(str(exc))
        except Exception:
            pass
        return 1

    finally:
        try:
            if "staging_exe" in locals() and os.path.exists(staging_exe):
                os.remove(staging_exe)
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
