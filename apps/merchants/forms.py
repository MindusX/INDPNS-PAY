from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

COUNTRY_NAMES = {"DO": "République dominicaine", "HT": "Haïti", "FR": "France", "ES": "Espagne",
                 "US": "États-Unis", "SN": "Sénégal", "CI": "Côte d'Ivoire", "GH": "Ghana", "NG": "Nigéria"}


class SignupForm(forms.Form):
    business_name = forms.CharField(label="Nom de l'entreprise", max_length=200)
    email = forms.EmailField(label="Adresse e-mail professionnelle")
    country = forms.ChoiceField(label="Pays d'activité")
    password = forms.CharField(label="Mot de passe (10 caractères minimum)", widget=forms.PasswordInput)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["country"].choices = [(c, COUNTRY_NAMES.get(c, c)) for c in settings.ENABLED_COUNTRIES]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if get_user_model().objects.filter(username=email).exists():
            raise forms.ValidationError("Un compte existe déjà avec cette adresse.")
        return email

    def clean_password(self):
        pwd = self.cleaned_data["password"]
        validate_password(pwd)
        return pwd


class LoginForm(AuthenticationForm):
    username = forms.EmailField(label="Adresse e-mail")

    def clean_username(self):
        return self.cleaned_data["username"].lower()


class ProfileForm(forms.ModelForm):
    class Meta:
        from .models import Merchant
        model = Merchant
        fields = ["business_name", "website", "support_email"]
        labels = {"business_name": "Nom de l'entreprise", "website": "Site web", "support_email": "E-mail de support"}


class OnboardingForm(forms.Form):
    business_name = forms.CharField(label="Nom de l'entreprise", max_length=200)
    country = forms.ChoiceField(label="Pays d'activité")

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["country"].choices = [(c, COUNTRY_NAMES.get(c, c)) for c in settings.ENABLED_COUNTRIES]
