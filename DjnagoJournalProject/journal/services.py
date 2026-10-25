"""Services partagés du journal — utilisés aussi par les modules 2, 3 et 5."""

from .models import Notification


class NotificationService:
    """Point d’entrée unique pour créer une notification utilisateur."""

    @staticmethod
    def envoyer(utilisateur, type, message):
        """
        Crée une notification pour ``utilisateur``.

        :param utilisateur: instance User
        :param type: valeur de Notification.Type (ex. 'rappel', 'vocale')
        :param message: texte court affiché dans le centre de notifications
        :return: Notification créée
        """
        if type not in Notification.Type.values:
            type = Notification.Type.SYSTEME
        message = (message or '').strip()
        if not message:
            raise ValueError('Le message de notification ne peut pas être vide.')
        return Notification.objects.create(
            recipient=utilisateur,
            type=type,
            message=message[:400],
        )
