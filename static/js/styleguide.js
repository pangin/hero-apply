// 스타일가이드의 대화상자 예시를 연다.
// 닫는 동작은 대화상자 안의 <form method="dialog">가 처리하므로 스크립트가 필요 없다.
const dialog = document.getElementById("demo-dialog");
const openButton = document.getElementById("demo-dialog-open");

openButton.addEventListener("click", () => {
  dialog.showModal();
});
