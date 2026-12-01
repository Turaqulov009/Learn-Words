from django.conf import settings
from django.db import models


class Category(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='categories')
    name = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = 'categories'
        ordering = ['name']
        unique_together = [('user', 'name')]

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    daily_goal = models.PositiveIntegerField(default=10)
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_practice_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f'Profile({self.user.username})'


class Word(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='words')
    english = models.CharField(max_length=200)
    translation = models.CharField(max_length=200)
    example = models.TextField(blank=True)
    pronunciation = models.CharField(max_length=200, blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='words',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = [('user', 'english')]

    def __str__(self):
        return self.english


class WordProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='word_progress')
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name='progress')
    times_practiced = models.PositiveIntegerField(default=0)
    times_correct = models.PositiveIntegerField(default=0)
    is_learned = models.BooleanField(default=False)
    is_difficult = models.BooleanField(default=False)
    last_practiced = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [('user', 'word')]
        verbose_name_plural = 'word progress'

    def __str__(self):
        status = 'learned' if self.is_learned else 'learning'
        return f'{self.word.english} ({status})'

    def register_attempt(self, correct: bool):
        self.times_practiced += 1
        if correct:
            self.times_correct += 1
            if self.times_correct >= 3 or (
                self.times_practiced >= 5 and (self.times_correct / self.times_practiced) >= 0.8
            ):
                self.is_learned = True
                self.is_difficult = False
        else:
            if self.times_practiced >= 2 and self.times_correct / max(self.times_practiced, 1) < 0.5:
                self.is_difficult = True
        self.save()


class PracticeSession(models.Model):
    FLASHCARDS = 'flashcards'
    MULTIPLE_CHOICE = 'multiple_choice'
    WORD_ORDER = 'word_order'
    MATCHING = 'matching'
    LISTENING = 'listening'
    FILL_BLANKS = 'fill_blanks'
    VIRTUAL_TUTOR = 'virtual_tutor'

    PRACTICE_TYPES = [
        (FLASHCARDS, 'Flashcards'),
        (MULTIPLE_CHOICE, 'Multiple Choice'),
        (WORD_ORDER, 'Word Order'),
        (MATCHING, 'Matching'),
        (LISTENING, 'Listening Practice'),
        (FILL_BLANKS, 'Fill in the Blanks'),
        (VIRTUAL_TUTOR, 'Virtual Tutor'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='practice_sessions')
    practice_type = models.CharField(max_length=30, choices=PRACTICE_TYPES)
    score = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)
    duration_seconds = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_practice_type_display()} — {self.score}/{self.total}'

    @property
    def accuracy(self):
        if not self.total:
            return 0
        return int(round((self.score / self.total) * 100))


class PracticeAnswer(models.Model):
    session = models.ForeignKey(PracticeSession, on_delete=models.CASCADE, related_name='answers')
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name='practice_answers')
    is_correct = models.BooleanField(default=False)
    user_answer = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        mark = '✓' if self.is_correct else '✗'
        return f'{mark} {self.word.english}'
