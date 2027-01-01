from django.db import models, transaction
from django.db.models import (
    Exists,
    F,
    OuterRef,
    Q,
    Subquery,
    UniqueConstraint,
    Value,
)
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone

from trcustoms.audit_logs import registry
from trcustoms.common.models import (
    DatesInfo,
    RatingClass,
    UserContentDatesInfo,
)
from trcustoms.engines.models import Engine
from trcustoms.genres.models import Genre
from trcustoms.levels.consts import FeatureType, LevelLinkType
from trcustoms.ownership import register_owner
from trcustoms.permissions import has_permission
from trcustoms.tags.models import Tag
from trcustoms.uploads.models import UploadedFile
from trcustoms.users.models import User, UserPermission
from trcustoms.walkthroughs.consts import WalkthroughStatus, WalkthroughType


@registry.register_model(name_getter=lambda instance: instance.name)
class LevelDuration(DatesInfo):
    name = models.CharField(max_length=100)
    position = models.IntegerField()

    class Meta:
        ordering = ["position"]
        constraints = [
            UniqueConstraint(Lower("name"), name="duration_name_unique"),
        ]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.name} (id={self.pk})"


@registry.register_model(name_getter=lambda instance: instance.name)
class LevelDifficulty(DatesInfo):
    name = models.CharField(max_length=100)
    position = models.IntegerField()

    class Meta:
        verbose_name_plural = "Level difficulties"
        ordering = ["position"]
        constraints = [
            UniqueConstraint(Lower("name"), name="difficulty_name_unique"),
        ]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.name} (id={self.pk})"


class LevelQuerySet(models.QuerySet):
    def public(self) -> models.QuerySet:
        return self.filter(
            is_deleted=False,
            is_approved=True,
            release_date__lte=timezone.localdate(),
        )

    def visible_to(self, user: User | None) -> models.QuerySet:
        visible = self.filter(is_deleted=False)
        if user is None or user.is_anonymous:
            return visible.public()
        if has_permission(user, UserPermission.VIEW_PENDING_LEVELS):
            return visible
        is_author = Exists(
            Level.authors.through.objects.filter(
                level_id=OuterRef("pk"), user_id=user.pk
            )
        )
        return visible.filter(
            Q(is_approved=True, release_date__lte=timezone.localdate())
            | is_author
        )

    def downloadable(self) -> models.QuerySet:
        return self.public().exclude(files__isnull=True)

    def with_rating_values(self) -> models.QuerySet:
        return self.annotate(
            rating_value=Coalesce(
                F("rating_class__position"),
                Value(-0.5),
                output_field=models.FloatField(),
            )
        )

    def with_labels(self) -> models.QuerySet:
        # Compare with every public release, independently of listing filters.
        public_levels = Level.objects.public()
        first_release = (
            public_levels.filter(authors=OuterRef("pk"))
            .order_by("release_date", F("created").asc(nulls_last=True), "pk")
            .values("pk")[:1]
        )
        # A second author makes a collaboration, which cannot be Best Work.
        has_coauthors = Exists(
            Level.authors.through.objects.filter(level_id=OuterRef("pk"))[1:]
        )
        best_work = (
            public_levels.filter(~has_coauthors)
            .filter(authors=OuterRef("pk"), rating_class__position__gt=0)
            # Award one release per author, even when rating classes tie.
            .order_by(
                "-rating_class__position",
                "-rating_count",
                "release_date",
                "pk",
            )
            .values("pk")[:1]
        )
        # Restrict the planner's hashed EXISTS subplans to this batch, rather
        # than calculating rankings for the whole catalogue before LIMIT.
        authors = User.objects.filter(
            authored_levels__pk__in=Subquery(self.values("pk")),
            authored_levels__pk=OuterRef("pk"),
            authored_levels__is_approved=True,
            authored_levels__release_date__lte=timezone.localdate(),
        )
        holiday_tags = Level.tags.through.objects.filter(
            level_id=OuterRef("pk"),
            tag__name__iregex=(
                r"^(Christmas|Easter|Halloween|New years|Samhain|Holiday)$"
            ),
        )
        return self.annotate(
            is_debut=Exists(
                authors.annotate(first_release=Subquery(first_release)).filter(
                    first_release=OuterRef("pk")
                )
            ),
            is_event=Exists(
                Level.events.through.objects.filter(level_id=OuterRef("pk"))
            ),
            is_holiday=Exists(holiday_tags),
            is_best_work=(
                ~has_coauthors
                & Exists(
                    authors.annotate(best_work=Subquery(best_work)).filter(
                        best_work=OuterRef("pk")
                    )
                )
            ),
        )

    def with_video_only_walkthroughs(self) -> models.QuerySet:
        return self.filter(
            walkthroughs__walkthrough_type=WalkthroughType.LINK,
            walkthroughs__status=WalkthroughStatus.APPROVED,
        ).exclude(
            id__in=Level.objects.filter(
                walkthroughs__walkthrough_type=WalkthroughType.TEXT,
                walkthroughs__status=WalkthroughStatus.APPROVED,
            )
        )

    def with_text_only_walkthroughs(self) -> models.QuerySet:
        return self.filter(
            walkthroughs__walkthrough_type=WalkthroughType.TEXT,
            walkthroughs__status=WalkthroughStatus.APPROVED,
        ).exclude(
            id__in=Level.objects.filter(
                walkthroughs__walkthrough_type=WalkthroughType.LINK,
                walkthroughs__status=WalkthroughStatus.APPROVED,
            )
        )

    def with_both_walkthroughs(self) -> models.QuerySet:
        return self.filter(
            walkthroughs__walkthrough_type=WalkthroughType.TEXT,
            walkthroughs__status=WalkthroughStatus.APPROVED,
        ).filter(
            walkthroughs__walkthrough_type=WalkthroughType.LINK,
            walkthroughs__status=WalkthroughStatus.APPROVED,
        )

    def with_no_walkthroughs(self) -> models.QuerySet:
        return self.exclude(walkthroughs__status=WalkthroughStatus.APPROVED)


class LevelManager(models.Manager.from_queryset(LevelQuerySet)):
    def get_queryset(self) -> LevelQuerySet:
        return super().get_queryset().filter(is_deleted=False)


@registry.register_model(
    name_getter=lambda instance: instance.name,
    url_getter=lambda object_id: f"/levels/{object_id}",
)
@register_owner(
    lambda obj, user: obj.uploader == user
    or obj.authors.filter(id=user.id).exists()
)
class Level(UserContentDatesInfo, DatesInfo):
    objects = LevelManager()
    all_objects = LevelQuerySet.as_manager()
    name = models.CharField(max_length=100)
    description = models.TextField(max_length=5000, null=True, blank=True)
    genres = models.ManyToManyField(Genre)
    tags = models.ManyToManyField(Tag, blank=True)
    engine = models.ForeignKey(Engine, on_delete=models.PROTECT)
    uploader = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_levels",
    )
    authors = models.ManyToManyField(User, related_name="authored_levels")
    trle_id = models.IntegerField(blank=True, null=True)

    difficulty = models.ForeignKey(
        LevelDifficulty, blank=True, null=True, on_delete=models.SET_NULL
    )
    duration = models.ForeignKey(
        LevelDuration, blank=True, null=True, on_delete=models.SET_NULL
    )

    cover = models.ForeignKey(
        UploadedFile, blank=True, null=True, on_delete=models.SET_NULL
    )

    is_pending_approval = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=False)
    has_been_approved = models.BooleanField(default=False, editable=False)
    is_deleted = models.BooleanField(
        default=False,
        help_text=(
            "Hide this level and all related content outside Django admin."
        ),
    )
    rejection_reason = models.CharField(max_length=500, null=True, blank=True)
    has_creative_ai = models.BooleanField(default=False)
    release_date = models.DateField(default=timezone.localdate, db_index=True)
    announced_at = models.DateTimeField(null=True, blank=True)

    rating_class = models.ForeignKey(
        RatingClass, blank=True, null=True, on_delete=models.SET_NULL
    )

    # denormalized fields for faster db lookups
    rating_count = models.PositiveIntegerField(default=0)
    review_count = models.PositiveIntegerField(default=0)
    walkthrough_count = models.PositiveIntegerField(default=0)
    download_count = models.IntegerField(default=0)
    last_file = models.OneToOneField(
        "LevelFile",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="+",
    )

    class Meta:
        base_manager_name = "all_objects"
        default_manager_name = "objects"
        ordering = ["-created"]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.name} (id={self.pk})"

    @property
    def is_released(self) -> bool:
        return self.release_date <= timezone.localdate()

    @property
    def is_public(self) -> bool:
        return not self.is_deleted and self.is_approved and self.is_released

    def add_file(self, file: UploadedFile) -> None:
        with transaction.atomic():
            level = Level.objects.select_for_update().get(pk=self.pk)
            if level.last_file and level.last_file.file_id == file.pk:
                return
            if not level.has_been_approved and not level.is_approved:
                first = level.files.order_by("version").first()
                if first:
                    # Collapse old pre-approval revisions as well as replacing
                    # the current draft. Keep version 1's download URL stable.
                    level.files.exclude(pk=first.pk).delete()
                    first.file = file
                    first.version = 1
                    first.is_active = True
                    first.save()
                else:
                    LevelFile.objects.create(level=level, file=file)
            else:
                LevelFile.objects.create(level=level, file=file)
        self.refresh_from_db(
            fields=["last_file", "download_count", "last_user_content_updated"]
        )

    def update_rating_count(self, save: bool = True) -> None:
        rating_count = self.ratings.count()
        if rating_count != self.rating_count:
            self.rating_count = rating_count
            if save:
                self.save(update_fields=["rating_count"])

    def update_review_count(self, save: bool = True) -> None:
        review_count = self.reviews.filter(is_hidden=False).count()
        if review_count != self.review_count:
            self.review_count = review_count
            if save:
                self.save(update_fields=["review_count"])

    def update_walkthrough_count(self, save: bool = True) -> None:
        walkthrough_count = self.walkthroughs.filter(
            status=WalkthroughStatus.APPROVED
        ).count()
        if walkthrough_count != self.walkthrough_count:
            self.walkthrough_count = walkthrough_count
            if save:
                self.save(update_fields=["walkthrough_count"])

    def update_download_count(self, save: bool = True) -> None:
        download_count = sum(
            list(self.files.values_list("download_count", flat=True)) + [0]
        )
        if download_count != self.download_count:
            self.download_count = download_count
            if save:
                self.save(update_fields=["download_count"])

    def update_last_file(self, save: bool = True) -> None:
        last_file = self.files.active().order_by("-version").first()
        if last_file != self.last_file:
            self.last_file = last_file
            if save:
                self.save()

    def update_last_user_content_updated(self, save: bool = True) -> None:
        self.last_user_content_updated = (
            max(self.files.values_list("created", flat=True))
            if self.files.count() > 1
            else None
        )
        if save:
            self.save(update_fields=["last_user_content_updated"])


class LevelScreenshot(DatesInfo):
    level = models.ForeignKey(
        Level, on_delete=models.CASCADE, related_name="screenshots"
    )

    file = models.ForeignKey(
        UploadedFile, blank=True, null=True, on_delete=models.SET_NULL
    )
    position = models.IntegerField(default=1)

    class Meta:
        ordering = ["position"]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.level.name} (screenshot id={self.pk})"


class LevelFileQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class LevelFile(DatesInfo):
    objects = LevelFileQuerySet.as_manager()

    level = models.ForeignKey(
        Level, on_delete=models.CASCADE, related_name="files"
    )

    file = models.ForeignKey(
        UploadedFile, blank=True, null=True, on_delete=models.SET_NULL
    )

    is_active = models.BooleanField(default=True)
    version = models.IntegerField()
    download_count = models.IntegerField(default=0)

    class Meta:
        ordering = ["version"]
        constraints = [
            UniqueConstraint(
                "level", "version", name="level_file_version_unique"
            ),
        ]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.level.name} (file id={self.pk})"


class LevelExternalLink(DatesInfo):
    level = models.ForeignKey(
        Level, on_delete=models.CASCADE, related_name="external_links"
    )
    url = models.URLField(max_length=256)
    position = models.IntegerField()
    link_type = models.CharField(
        choices=LevelLinkType.choices,
        max_length=2,
    )

    class Meta:
        ordering = ["level", "position"]
        constraints = [
            UniqueConstraint(
                "level", Lower("url"), name="level_external_link_unique"
            ),
        ]
        default_permissions = []

    def __str__(self) -> str:
        return f"{self.url} (level_id={self.level.pk})"


class FeaturedLevel(DatesInfo):
    class Meta:
        default_permissions = []

    level = models.ForeignKey(
        Level, on_delete=models.CASCADE, related_name="+"
    )
    feature_type = models.CharField(choices=FeatureType.choices, max_length=24)

    chosen_genre = models.ForeignKey(
        Genre,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
