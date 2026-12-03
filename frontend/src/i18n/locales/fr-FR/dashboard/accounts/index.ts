export default {
  title: 'Comptes',
  details: {
    title: {
      view: 'Détails de la transaction',
      edit: 'Modifier la transaction',
      delete: 'Supprimer la transaction',
      link: 'Lier à un abonnement existant',
    },
    editModal: {
      categoryPickerPlaceholder: 'Sélectionner une catégorie',
      AccountSelectorPlaceholder: 'Sélectionner un compte',
      labelPlaceholder: 'Nom',
    },
    deleteModal: {
      warning: 'Cette action est irréversible. La transaction « {label} » sera définitivement supprimée.',
      confirm: 'Confirmer la suppression'
    },
    linkButton: 'Lier à un abonnement existant',
    linkModal: {
      warningDiffer: 'Le montant diffère de l\'abonnement.',
      warningDifferNote: 'Si c\'est intentionnel, veuillez ignorer ce message.'
    },
    recurringModal: {
      selectPlaceholder: 'Sélectionner un abonnement'
    },
    error: {
      wentWrong: 'Quelque chose s\'est mal passé',
      transactionNotFound: 'Impossible de trouver la transaction'
    }
  }
}