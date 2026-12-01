from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, PasswordChangeForm
from django.contrib.auth.models import User

from .models import Category, UserProfile, Word


class SignUpForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('username', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs['class'] = 'form-control'
            field.help_text = ''


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Username'})
        self.fields['password'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Password'})


class WordForm(forms.ModelForm):
    new_category = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Or type a new category',
        }),
        label='New category',
    )

    class Meta:
        model = Word
        fields = ('english', 'translation', 'example', 'pronunciation', 'category')
        widgets = {
            'english': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'e.g. adventure',
            }),
            'translation': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'e.g. sarguzasht',
            }),
            'example': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional example sentence using this word',
            }),
            'pronunciation': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Optional, e.g. /ədˈven.tʃər/',
            }),
            'category': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['category'].required = False
        self.fields['category'].empty_label = 'No category'
        if user is not None:
            self.fields['category'].queryset = Category.objects.filter(user=user)

    def clean_english(self):
        english = self.cleaned_data['english'].strip()
        qs = Word.objects.filter(user=self.user, english__iexact=english)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('You already added this word.')
        return english

    def save(self, commit=True):
        word = super().save(commit=False)
        new_cat = (self.cleaned_data.get('new_category') or '').strip()
        if new_cat and self.user:
            category, _ = Category.objects.get_or_create(user=self.user, name=new_cat)
            word.category = category
        if commit:
            word.save()
        return word


class SettingsForm(forms.ModelForm):
    first_name = forms.CharField(
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First name'}),
    )

    class Meta:
        model = UserProfile
        fields = ('daily_goal',)
        widgets = {
            'daily_goal': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1,
                'max': 100,
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None:
            self.fields['first_name'].initial = user.first_name

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if self.user is not None:
            self.user.first_name = self.cleaned_data.get('first_name', '').strip()
            if commit:
                self.user.save(update_fields=['first_name'])
        return profile


class AppPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
            field.help_text = ''
