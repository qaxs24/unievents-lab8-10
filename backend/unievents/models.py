import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Users(BaseUserManager):
    def create_user(self, email, password, **fields):
        user = self.model(email=email.strip().casefold(), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    class Role(models.TextChoices):
        PARTICIPANT = "PARTICIPANT"
        ORGANIZER = "ORGANIZER"
        MODERATOR = "MODERATOR"
        ADMIN = "ADMIN"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    email = models.EmailField(max_length=255, unique=True)
    password = models.CharField(max_length=255, db_column="password_hash")
    role = models.CharField(max_length=20, choices=Role, default=Role.PARTICIPANT)
    created_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)
    email_verified = models.BooleanField(default=False)
    objects = Users()
    USERNAME_FIELD = "email"

    class Meta:
        db_table = "users"
        constraints = [models.CheckConstraint(condition=Q(role__in=["PARTICIPANT", "ORGANIZER", "MODERATOR", "ADMIN"]),
                                              name="user_role_allowed")]


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "categories"


class Venue(models.Model):
    building = models.CharField(max_length=100)
    room = models.CharField(max_length=40, blank=True)
    capacity = models.PositiveIntegerField()

    @property
    def label(self):
        return " · ".join(filter(None, [self.building, self.room]))

    class Meta:
        db_table = "venues"
        constraints = [
            models.UniqueConstraint(fields=["building", "room"], name="venue_building_room_unique"),
            models.CheckConstraint(condition=Q(capacity__gt=0), name="venue_capacity_positive"),
        ]


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        PUBLISHED = "PUBLISHED"
        CANCELLED = "CANCELLED"
        COMPLETED = "COMPLETED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organizer = models.ForeignKey(User, on_delete=models.PROTECT)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT, null=True)
    title = models.CharField(max_length=180)
    description = models.TextField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status, default=Status.PUBLISHED)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "events"
        indexes = [models.Index(fields=["status", "starts_at", "category"], name="idx_events_catalog")]
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gt=0), name="event_capacity_positive"),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="event_dates_ordered"),
            models.CheckConstraint(
                condition=Q(status__in=["DRAFT", "PUBLISHED", "CANCELLED", "COMPLETED"]), name="event_status_allowed"
            ),
        ]


class Registration(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        CONFIRMED = "CONFIRMED"
        CANCELLED = "CANCELLED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="registrations")
    status = models.CharField(max_length=20, choices=Status)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "registrations"
        indexes = [models.Index(fields=["event", "status"], name="idx_registrations_event_status")]
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="registration_user_event_unique"),
            models.CheckConstraint(condition=Q(status__in=["PENDING", "CONFIRMED", "CANCELLED"]),
                                   name="registration_status_allowed"),
        ]


class Ticket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    registration = models.OneToOneField(Registration, on_delete=models.CASCADE)
    qr_token = models.CharField(max_length=96, unique=True)
    checked_in_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "tickets"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.PROTECT, null=True)
    channel = models.CharField(max_length=20)
    status = models.CharField(max_length=20)
    sent_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "notifications"
        indexes = [models.Index(fields=["status", "created_at"], name="idx_notifications_delivery")]
        constraints = [
            models.CheckConstraint(condition=Q(channel__in=["EMAIL", "PUSH"]), name="notification_channel_allowed"),
            models.CheckConstraint(condition=Q(status__in=["PENDING", "SENT", "FAILED"]), name="notification_status_allowed"),
        ]


class Feedback(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.PROTECT)
    rating = models.SmallIntegerField()
    comment = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "feedback"
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="feedback_user_event_unique"),
            models.CheckConstraint(condition=Q(rating__range=(1, 5)), name="feedback_rating_range"),
        ]


class LoginAttempt(models.Model):
    email = models.EmailField(max_length=255)
    ip = models.GenericIPAddressField(null=True)
    result = models.CharField(max_length=20)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)


class LoginLimit(models.Model):
    key = models.CharField(primary_key=True, max_length=64)
    failures = models.PositiveIntegerField(default=0)
    window_started = models.DateTimeField()
    locked_until = models.DateTimeField(null=True)
