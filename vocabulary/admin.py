from django.contrib import admin

from .models import Category, PracticeAnswer, PracticeSession, UserProfile, Word, WordProgress


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'daily_goal', 'current_streak', 'longest_streak', 'last_practice_date')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'user')
    list_filter = ('user',)


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    list_display = ('english', 'translation', 'user', 'category', 'created_at')
    list_filter = ('user', 'category')
    search_fields = ('english', 'translation')


@admin.register(WordProgress)
class WordProgressAdmin(admin.ModelAdmin):
    list_display = ('word', 'user', 'is_learned', 'is_difficult', 'times_correct', 'times_practiced')
    list_filter = ('is_learned', 'is_difficult', 'user')


class PracticeAnswerInline(admin.TabularInline):
    model = PracticeAnswer
    extra = 0
    readonly_fields = ('word', 'is_correct', 'user_answer', 'created_at')


@admin.register(PracticeSession)
class PracticeSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'practice_type', 'score', 'total', 'points', 'duration_seconds', 'created_at')
    list_filter = ('practice_type', 'user')
    inlines = [PracticeAnswerInline]


@admin.register(PracticeAnswer)
class PracticeAnswerAdmin(admin.ModelAdmin):
    list_display = ('session', 'word', 'is_correct', 'user_answer', 'created_at')
    list_filter = ('is_correct',)
