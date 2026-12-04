"""Load the local model in memory before a demo.

The first Ollama call loads several GB from disk (about a minute here);
the next ones answer in about a second. Run this once beforehand:
    python manage.py ai_warmup
"""

import time

from django.core.management.base import BaseCommand, CommandError

from ai.providers import get_provider
from ai.providers.base import AIProviderError


class Command(BaseCommand):
    help = "Load the configured AI model in memory (Ollama only)."

    def handle(self, *args, **options):
        provider = get_provider()
        if not hasattr(provider, "warm_up"):
            self.stdout.write(f"Provider '{provider.name}': nothing to warm up.")
            return
        self.stdout.write(f"Loading {provider.model_name}…")
        started = time.perf_counter()
        try:
            provider.warm_up()
        except AIProviderError as error:
            raise CommandError(f"Model not loaded ({error.code}): is Ollama running?") from error
        self.stdout.write(self.style.SUCCESS(f"Ready in {time.perf_counter() - started:.1f} s."))
