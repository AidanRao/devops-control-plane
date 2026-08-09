from dataclasses import dataclass


@dataclass
class CommandExecutionResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    output_truncated: bool = False
