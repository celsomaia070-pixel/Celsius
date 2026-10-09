"""Prioridade interativa com envelhecimento e alternância entre identidades.

Só escolhe pedidos que ainda aguardam; nunca interrompe uma execução.
O coordenador mantém os limites, a ordem da conversa e a autorização.
"""

from time import perf_counter


def queue_priority(job) -> str:
    return "interactive" if job.intent in {"general", "conversation"} else "task"


class QueueScheduler:
    def __init__(self, *, max_interactive_burst=2, aging_seconds=30.0, clock=perf_counter):
        if not 1 <= max_interactive_burst <= 8 or not 1 <= aging_seconds <= 300:
            raise ValueError("Limites de prioridade inválidos.")
        self.max_interactive_burst = max_interactive_burst
        self.aging_seconds = aging_seconds
        self.clock = clock
        self._interactive_run = 0
        self._last_owner = ""

    def next_index(self, jobs) -> int:
        """Envelhecimento vence prioridade; dentro da classe, alterna usuários."""
        now = self.clock()
        oldest = min(range(len(jobs)), key=lambda index: jobs[index].enqueued_at)
        if now - jobs[oldest].enqueued_at >= self.aging_seconds:
            return oldest
        interactive = [i for i, job in enumerate(jobs) if queue_priority(job) == "interactive"]
        tasks = [i for i, job in enumerate(jobs) if queue_priority(job) == "task"]
        candidates = (
            interactive
            if interactive and (not tasks or self._interactive_run < self.max_interactive_burst)
            else tasks
        )
        for index in candidates:
            if jobs[index].principal.id != self._last_owner:
                return index
        return candidates[0]

    def dispatched(self, job) -> None:
        # Cancelamentos antes do despacho não consomem a cota interativa.
        self._interactive_run = (
            self._interactive_run + 1 if queue_priority(job) == "interactive" else 0
        )
        self._last_owner = job.principal.id
