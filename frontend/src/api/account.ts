export interface AccountBase {
    public_id: string;
    label: string;
    currency: string;
}

export interface Account extends AccountBase {
    initial_balance: number;
    balance: number;
    created_at: Date;
}
