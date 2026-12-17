/**
 * 应用根容器样式。
 *
 * #root 只有 height:100% 而没有 display:flex，因此根容器必须自己声明
 * 高度（h-screen）并成为 flex 容器，否则内部 flex-1 / h-full 的子视图
 * 会因为没有确定高度而塌成 0px（表现为「点了按钮页面全是空的」）。
 */
export function getAppMainLayoutClasses() {
  return {
    main: 'h-screen w-full flex overflow-hidden bg-dark-800 text-gray-100',
  }
}
