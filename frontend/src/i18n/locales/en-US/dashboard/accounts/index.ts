export default {
  title: 'Accounts',
  details: {
    title: {
      view: 'Transaction details',
      edit: 'Modify transaction',
      delete: 'Delete transaction',
      link: 'Link to existing recurring',
    },
    editModal: {
      categoryPickerPlaceholder: 'Choose the category',
      AccountSelectorPlaceholder: 'Choose account',
      labelPlaceholder: 'Label',
    },
    deletePopup: {
      warning: 'This action cannot be undone. The transaction « {label} » will be permanently deleted.',
      confirm: 'Confirm deletion'
    },
    linkButton: 'Link to existing recurring',
    linkModal: {
      warningDiffer: 'Amount differs from recurring transaction.',
      warningDifferNote: 'If it is intentional, please disregard this message.'
    },
    recurringModal: {
      selectPlaceholder: 'Choose recurring'
    },
    error: {
      wentWrong: 'Something went wrong',
      transactionNotFound: 'Unable to find the transaction'
    }
  }
}