"""Automation app models."""
import uuid
from django.db import models


class AutomationTask(models.Model):
    """Represents a single web automation job."""

    class Status(models.TextChoices):
        PENDING   = 'pending',   'Pending'
        RUNNING   = 'running',   'Running'
        SUCCESS   = 'success',   'Success'
        FAILED    = 'failed',    'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    class Step(models.TextChoices):
        IDLE            = 'idle',             'Idle'
        VALIDATING      = 'validating_phone', 'Validating Phone'
        ANALYZING_SITE  = 'analyzing_site',   'Analyzing Website'
        LAUNCHING       = 'launching_browser','Launching Browser'
        REGISTERING     = 'registering',      'Registering Account'
        LOGGING_IN      = 'logging_in',       'Logging In'
        SOLVING_CAPTCHA = 'solving_captcha',  'Solving CAPTCHA'
        FINDING_OTP     = 'finding_otp',      'Finding OTP Page'
        TRIGGERING_OTP  = 'triggering_otp',   'Triggering OTP'
        DONE            = 'done',             'Done'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    url         = models.URLField(max_length=2048)
    phone       = models.CharField(max_length=20)
    country_code = models.CharField(max_length=5, default='US')
    status      = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    current_step = models.CharField(max_length=30, choices=Step.choices, default=Step.IDLE)
    progress    = models.IntegerField(default=0)           # 0-100
    logs        = models.JSONField(default=list)           # list of log strings
    result      = models.JSONField(default=dict, blank=True)
    error       = models.TextField(blank=True, default='')
    celery_task_id = models.CharField(max_length=255, blank=True, default='')
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Automation Task'
        verbose_name_plural = 'Automation Tasks'

    def __str__(self):
        return f"[{self.status}] {self.url} → {self.phone}"

    def add_log(self, message: str):
        """Append a log message and save."""
        self.logs = list(self.logs) + [message]
        self.save(update_fields=['logs', 'updated_at'])
