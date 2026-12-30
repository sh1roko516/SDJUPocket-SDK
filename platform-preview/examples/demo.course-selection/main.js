// 仅演示本地筛选，不访问学校或提交选课。
export function filterCourses(courses, keyword) {
    return courses.filter(course => course.name.includes(keyword))
}
