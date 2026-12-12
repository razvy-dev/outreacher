import { ProductEdit } from "@/components/products/product-edit";

export default async function ProductPage({
  params,
}: {
  params: Promise<{ productId: string }>;
}) {
  const { productId } = await params;
  return <ProductEdit productId={productId} />;
}
