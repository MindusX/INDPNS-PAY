from django import forms
from .models import ContactMessage


class ContactForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "topic", "message"]
        labels = {"name": "Nom", "email": "E-mail", "topic": "Sujet", "message": "Message"}
        widgets = {"message": forms.Textarea(attrs={"rows": 6})}
