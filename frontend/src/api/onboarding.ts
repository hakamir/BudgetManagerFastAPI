import api from './axios';
import type {AxiosResponse} from "axios";


export interface OnboardingStatus {
    completed_steps: string[];
    next_step: string | null;
    is_complete: boolean;
}


export const userOnboardingStatusRequest = async (): Promise<AxiosResponse<OnboardingStatus>> => {
    return api.get('/api/users/me/onboarding');
}