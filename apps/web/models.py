from django.db import models


class ContactMessage(models.Model):
    TOPICS = [("sales", "Ouvrir un compte / partenariat"), ("support", "Support technique"),
              ("compliance", "Conformité"), ("other", "Autre")]
    name = models.CharField(max_length=120)
    email = models.EmailField()
    topic = models.CharField(max_length=12, choices=TOPICS, default="support")
    message = models.TextField(max_length=4000)
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} <{self.email}>"
