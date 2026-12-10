import { ReviewsPage, reviewsMetadata } from "@/components/reviews/reviews-page";

export const metadata = reviewsMetadata("fr");
export default function Page() { return <ReviewsPage locale="fr" />; }
